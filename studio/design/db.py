"""Owner-scoped SQLite metadata for the Phase 9 creative workspace."""

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from studio import store


SCHEMA = """
CREATE TABLE IF NOT EXISTS design_projects (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    origin_photo_id TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'creative',
    name TEXT NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    current_version_id TEXT,
    favourite INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_design_projects_owner
    ON design_projects (owner_id, updated DESC);

CREATE TABLE IF NOT EXISTS design_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    parent_version_id TEXT,
    root_version_id TEXT NOT NULL,
    branch_id TEXT NOT NULL,
    depth INTEGER NOT NULL DEFAULT 0,
    owner_id TEXT NOT NULL,
    original_image_id TEXT NOT NULL,
    image_rel TEXT NOT NULL,
    image_hash TEXT NOT NULL,
    mask_rel TEXT,
    label TEXT NOT NULL,
    user_prompt TEXT,
    selected_region_json TEXT,
    ai_model TEXT NOT NULL DEFAULT 'offline-copy',
    editing_params_json TEXT NOT NULL DEFAULT '{}',
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    bytes INTEGER NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    user_id TEXT NOT NULL,
    approval_status TEXT NOT NULL DEFAULT 'draft',
    generation_cost REAL,
    favourite INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (project_id) REFERENCES design_projects(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_version_id) REFERENCES design_versions(id)
);
CREATE INDEX IF NOT EXISTS idx_design_versions_project
    ON design_versions (project_id, created);
CREATE INDEX IF NOT EXISTS idx_design_versions_parent
    ON design_versions (parent_version_id);

CREATE TABLE IF NOT EXISTS selection_masks (
    id TEXT PRIMARY KEY,
    version_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    rel TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    region_json TEXT,
    created REAL NOT NULL,
    FOREIGN KEY (version_id) REFERENCES design_versions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS selection_sessions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    mask_rel TEXT NOT NULL,
    history_json TEXT NOT NULL DEFAULT '[]',
    cursor INTEGER NOT NULL DEFAULT 0,
    region_json TEXT,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    FOREIGN KEY (version_id) REFERENCES design_versions(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_selection_sessions_version
    ON selection_sessions (version_id, owner_id);

CREATE TABLE IF NOT EXISTS generation_history (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS marketing_projects (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS marketing_templates (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS brand_kits (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS processing_jobs (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS model_usage (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS user_quotas (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS approved_designs (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
    created REAL NOT NULL, updated REAL NOT NULL, data_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS generation_jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    parent_version_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    preset TEXT NOT NULL,
    params_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued',
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    version_id TEXT,
    cancel INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    started REAL,
    finished REAL,
    FOREIGN KEY (project_id) REFERENCES design_projects(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_generation_jobs_owner
    ON generation_jobs (owner_id, created DESC);
CREATE INDEX IF NOT EXISTS idx_generation_jobs_status
    ON generation_jobs (status, created ASC);
"""


def db_path():
    custom = os.getenv("DHAAGA_DESIGN_DB", "").strip()
    root = Path(custom).expanduser().resolve() if custom else store.DATA / "design.sqlite"
    root.parent.mkdir(parents=True, exist_ok=True)
    return root


def database():
    conn = sqlite3.connect(str(db_path()), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def connect():
    conn = database()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def now():
    return time.time()


def project(conn, pid, owner):
    row = conn.execute(
        "SELECT * FROM design_projects WHERE id = ? AND owner_id = ?",
        (pid, owner),
    ).fetchone()
    if row is None:
        raise FileNotFoundError("That design project is unavailable.")
    return row


def version(conn, vid, owner):
    row = conn.execute(
        "SELECT * FROM design_versions WHERE id = ? AND owner_id = ?",
        (vid, owner),
    ).fetchone()
    if row is None:
        raise FileNotFoundError("That design version is unavailable.")
    return row


def versions_for(conn, pid, owner):
    return conn.execute(
        "SELECT * FROM design_versions WHERE project_id = ? AND owner_id = ? "
        "ORDER BY created ASC, depth ASC, id ASC",
        (pid, owner),
    ).fetchall()
