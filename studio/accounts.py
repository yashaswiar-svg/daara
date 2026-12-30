"""Optional multi-user accounts, sessions, quotas and rate limiting for public deployments."""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path

from . import store

USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
OWNER_ID = re.compile(r"^[a-f0-9]{16}$")
COOKIE = "dhaaga_session"
LOCK = threading.RLock()
RATES = {}


def public_mode():
    return os.getenv("DHAAGA_PUBLIC") == "1"


def limits():
    def number(name, default):
        try:
            return max(1, int(os.getenv(name, default)))
        except ValueError:
            return default

    return {
        "max_photos": number("DHAAGA_MAX_PHOTOS", 40),
        "max_bytes": number("DHAAGA_MAX_BYTES", 209715200),
        "rate_per_min": number("DHAAGA_RATE_PER_MIN", 60),
        "session_hours": number("DHAAGA_SESSION_HOURS", 168),
    }


def db_path():
    custom = os.getenv("DHAAGA_AUTH_DB")
    root = Path(custom).expanduser().resolve() if custom else store.DATA / "auth.sqlite"
    root.parent.mkdir(parents=True, exist_ok=True)
    return root


def database():
    conn = sqlite3.connect(str(db_path()), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created REAL NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL, expires REAL NOT NULL)"
    )
    return conn


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode("utf8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return "scrypt$" + salt.hex() + "$" + key.hex()


def verify_password(password, stored):
    try:
        algo, salt, expected = stored.split("$")
        if algo != "scrypt":
            return False
        actual = hash_password(password, bytes.fromhex(salt)).split("$")[2]
        return hmac.compare_digest(actual, expected)
    except (AttributeError, ValueError):
        return False


def token_hash(token):
    return hashlib.sha256(token.encode("utf8")).hexdigest()


def purge_expired(conn):
    conn.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))


def _session(conn, owner_id):
    token = secrets.token_urlsafe(32)
    expires = time.time() + limits()["session_hours"] * 3600
    conn.execute(
        "INSERT INTO sessions (token_hash, owner_id, expires) VALUES (?, ?, ?)",
        (token_hash(token), owner_id, expires),
    )
    conn.commit()
    return token


def register(username, password):
    username = (username or "").strip()
    if not USERNAME.fullmatch(username):
        raise ValueError("Use 3–32 letters, numbers, dots, dashes or underscores.")
    if not isinstance(password, str) or len(password) < 8 or len(password) > 256:
        raise ValueError("Choose a password of at least 8 characters.")
    owner_id = secrets.token_hex(8)
    with LOCK, _connect() as conn:
        try:
            conn.execute(
                "INSERT INTO users (id, username, password_hash, created) VALUES (?, ?, ?, ?)",
                (owner_id, username, hash_password(password), time.time()),
            )
        except sqlite3.IntegrityError as exc:
            raise ValueError("That username is already taken.") from exc
        return owner_id, _session(conn, owner_id)


@contextmanager
def _connect():
    conn = database()
    try:
        yield conn
    finally:
        conn.close()


def login(username, password):
    with LOCK, _connect() as conn:
        purge_expired(conn)
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username or "",)
        ).fetchone()
        if not row or not verify_password(password or "", row["password_hash"]):
            raise ValueError("Incorrect username or password.")
        return row["id"], _session(conn, row["id"])


def owner_from_token(token):
    if not token or not isinstance(token, str):
        return None
    with LOCK, _connect() as conn:
        purge_expired(conn)
        row = conn.execute(
            "SELECT owner_id FROM sessions WHERE token_hash = ?", (token_hash(token),)
        ).fetchone()
        return row["owner_id"] if row and OWNER_ID.fullmatch(row["owner_id"]) else None


def logout(token):
    if not token:
        return
    with LOCK, _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
        conn.commit()


def check_rate(owner, now=None):
    now = time.time() if now is None else now
    limit = limits()["rate_per_min"]
    with LOCK:
        times = RATES.setdefault(owner, deque())
        while times and now - times[0] >= 60:
            times.popleft()
        if len(times) >= limit:
            raise PermissionError("Too many requests. Try again shortly.")
        times.append(now)


def usage(owner):
    root = store.owner_root(owner)
    files, total = 0, 0
    if root.is_dir():
        for p in root.rglob("*"):
            if p.is_file():
                files += 1
                total += p.stat().st_size
    photos = len(list(root.glob("*/manifest.json"))) if root.is_dir() else 0
    return {"photos": photos, "bytes": total, "files": files}


def check_quota(owner):
    if not public_mode() or not owner:
        return
    cap = limits()
    used = usage(owner)
    if used["photos"] >= cap["max_photos"]:
        raise PermissionError("Photo limit reached for this account.")
    if used["bytes"] >= cap["max_bytes"]:
        raise PermissionError("Storage limit reached for this account.")


def cookie_flags():
    secure = os.getenv("DHAAGA_SECURE_COOKIES") == "1"
    return {
        "key": COOKIE,
        "httponly": True,
        "samesite": "lax",
        "secure": secure,
        "path": "/",
        "max_age": limits()["session_hours"] * 3600,
    }
