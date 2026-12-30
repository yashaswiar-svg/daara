"""Owner-scoped SQLite-backed generation job queue for Phase 9."""

import json
import os
import re
import threading
import uuid

from studio import store
from studio.design import db, providers, versions

ID_RE = re.compile(r"^[a-f0-9]{32}$")
ACTIVE = ("queued", "running")
_lock = threading.Lock()
_cond = threading.Condition(_lock)
_worker = None


def _inline():
    return os.getenv("DHAAGA_JOBS_INLINE", "").strip() == "1"


def max_active():
    try:
        value = int(os.getenv("DHAAGA_DESIGN_MAX_JOBS", "").strip() or 8)
    except ValueError:
        value = 8
    return max(1, min(64, value))


def _id(value, label="Job"):
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise FileNotFoundError(f"That {label} is unavailable.")
    return value


def _serialize(row):
    data = dict(row)
    data.pop("owner_id", None)
    data.pop("cancel", None)
    data["params"] = json.loads(data.pop("params_json") or "{}")
    return data


def _row(jid, owner):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM generation_jobs WHERE id = ? AND owner_id = ?",
            (_id(jid), owner),
        ).fetchone()
    if row is None:
        raise FileNotFoundError("That generation job is unavailable.")
    return row


def _progress(jid, value):
    with db.connect() as conn:
        conn.execute(
            "UPDATE generation_jobs SET progress = ?, updated = ? WHERE id = ?",
            (max(0.0, min(1.0, float(value))), db.now(), jid),
        )


def _cancelled(jid):
    with db.connect() as conn:
        row = conn.execute("SELECT cancel FROM generation_jobs WHERE id = ?", (jid,)).fetchone()
    return bool(row and row["cancel"])


def _finish(jid, status, progress=1.0, version_id=None, error=None):
    with db.connect() as conn:
        conn.execute(
            "UPDATE generation_jobs SET status = ?, progress = ?, version_id = ?, "
            "error = ?, finished = ?, updated = ? WHERE id = ?",
            (status, progress, version_id, error, db.now(), db.now(), jid),
        )


def _next():
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM generation_jobs WHERE status = 'queued' AND cancel = 0 "
            "ORDER BY created ASC, id ASC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE generation_jobs SET status = 'running', progress = 0.05, "
            "started = ?, updated = ? WHERE id = ?",
            (db.now(), db.now(), row["id"]),
        )
        return row


def _run(jid):
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM generation_jobs WHERE id = ? AND status IN ('queued', 'running') "
            "AND cancel = 0",
            (jid,),
        ).fetchone()
        if row is None:
            return
        if row["status"] == "queued":
            conn.execute(
                "UPDATE generation_jobs SET status = 'running', progress = 0.05, "
                "started = ?, updated = ? WHERE id = ?",
                (db.now(), db.now(), jid),
            )
            row = conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (jid,)).fetchone()
    job = dict(row)
    try:
        with store.scoped(job["owner_id"]):
            from studio.design import generate

            result = generate.run(
                job["project_id"],
                job["parent_version_id"],
                job["preset"],
                json.loads(job["params_json"] or "{}"),
                progress=lambda value: _progress(jid, value),
                cancelled=lambda: _cancelled(jid),
            )
        if _cancelled(jid):
            _finish(jid, "cancelled", 0.0)
        else:
            _finish(jid, "succeeded", 1.0, version_id=result["id"])
    except Exception as exc:
        _finish(jid, "failed", error=str(exc)[:400])


def _loop():
    while True:
        with _cond:
            row = _next()
            if row is None:
                _cond.wait(timeout=2.0)
                continue
        _run(row["id"])


def _start():
    global _worker
    with _cond:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_loop, name="dhaaga-jobs", daemon=True)
            _worker.start()


def enqueue(project_id, parent_version_id, model_id, preset, params=None):
    owner = versions.owner_id()
    pid = versions._id(project_id, "project")
    vid = versions._id(parent_version_id, "version")
    model = providers.resolve(model_id)
    if model["kind"] != "generation" or preset not in model["presets"]:
        raise ValueError("Choose a supported model and generation preset.")
    payload = params if isinstance(params, dict) else {}
    if len(json.dumps(payload, ensure_ascii=False)) > 4096:
        raise ValueError("Generation parameters are too large.")
    with db.connect() as conn:
        versions.db.project(conn, pid, owner)
        versions.db.version(conn, vid, owner)
        active = conn.execute(
            "SELECT COUNT(*) FROM generation_jobs WHERE owner_id = ? AND status IN ('queued', 'running')",
            (owner,),
        ).fetchone()[0]
        if active >= max_active():
            raise PermissionError("Generation queue is full. Wait for running jobs to finish.")
        jid, stamp = uuid.uuid4().hex, db.now()
        conn.execute(
            "INSERT INTO generation_jobs "
            "(id, project_id, parent_version_id, owner_id, model_id, preset, params_json, "
            "status, progress, created, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?)",
            (jid, pid, vid, owner, model_id, preset, json.dumps(payload, sort_keys=True), stamp, stamp),
        )
    if _inline():
        _run(jid)
    else:
        _start()
        with _cond:
            _cond.notify()
    return _serialize(_row(jid, owner))


def list_jobs(limit=50):
    owner = versions.owner_id()
    count = max(1, min(200, int(limit or 50)))
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM generation_jobs WHERE owner_id = ? ORDER BY created DESC, id DESC LIMIT ?",
            (owner, count),
        ).fetchall()
    return [_serialize(row) for row in rows]


def get_job(jid):
    return _serialize(_row(jid, versions.owner_id()))


def cancel(jid):
    owner = versions.owner_id()
    with db.connect() as conn:
        row = _row(jid, owner)
        if row["status"] not in ACTIVE:
            return _serialize(row)
        conn.execute(
            "UPDATE generation_jobs SET cancel = 1, updated = ? WHERE id = ? AND owner_id = ?",
            (db.now(), row["id"], owner),
        )
        return _serialize(_row(jid, owner))


def cleanup(max_age=86400):
    owner = versions.owner_id()
    cutoff = db.now() - max(60, int(max_age))
    with db.connect() as conn:
        conn.execute(
            "DELETE FROM generation_jobs WHERE owner_id = ? AND status NOT IN ('queued', 'running') "
            "AND finished IS NOT NULL AND finished < ?",
            (owner, cutoff),
        )
