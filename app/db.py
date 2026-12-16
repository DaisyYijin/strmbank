from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    csrf_token TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS libraries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'openlist'
        CHECK (source_type IN ('openlist', 'webdav', 'p115')),
    source_url TEXT NOT NULL DEFAULT '',
    source_path TEXT NOT NULL DEFAULT '/',
    source_username TEXT NOT NULL DEFAULT '',
    source_password TEXT NOT NULL DEFAULT '',
    output_dir TEXT NOT NULL,
    base_url TEXT NOT NULL,
    query_string TEXT NOT NULL DEFAULT '',
    url_mode TEXT NOT NULL DEFAULT 'direct' CHECK (url_mode IN ('direct', 'gateway')),
    extensions TEXT NOT NULL,
    image_extensions TEXT NOT NULL DEFAULT '',
    data_extensions TEXT NOT NULL DEFAULT '',
    exclude_patterns TEXT NOT NULL DEFAULT '',
    overwrite INTEGER NOT NULL DEFAULT 1,
    delete_orphans INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    interval_minutes INTEGER NOT NULL DEFAULT 0,
    last_run_at TEXT,
    last_status TEXT NOT NULL DEFAULT 'never',
    last_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    library_id INTEGER REFERENCES libraries(id) ON DELETE SET NULL,
    library_name TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'generate',
    status TEXT NOT NULL DEFAULT 'running',
    "trigger" TEXT NOT NULL DEFAULT 'manual',
    started_at TEXT NOT NULL,
    finished_at TEXT,
    total INTEGER NOT NULL DEFAULT 0,
    created INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    skipped INTEGER NOT NULL DEFAULT 0,
    conflicts INTEGER NOT NULL DEFAULT 0,
    deleted INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    errors_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS artifacts (
    library_id INTEGER NOT NULL REFERENCES libraries(id) ON DELETE CASCADE,
    output_dir TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    source_rel TEXT NOT NULL,
    url TEXT NOT NULL,
    pickcode TEXT NOT NULL DEFAULT '',
    generated_at TEXT NOT NULL,
    PRIMARY KEY (library_id, rel_path)
);

CREATE INDEX IF NOT EXISTS idx_runs_started ON runs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_artifacts_library ON artifacts (library_id);

CREATE TABLE IF NOT EXISTS media_sync_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    source_path TEXT NOT NULL,
    output_dir TEXT NOT NULL,
    extensions TEXT NOT NULL,
    image_extensions TEXT NOT NULL DEFAULT '',
    data_extensions TEXT NOT NULL DEFAULT '',
    cron_expression TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS media_sync_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    last_event_id INTEGER NOT NULL DEFAULT 0,
    last_event_time INTEGER NOT NULL DEFAULT 0,
    full_last_at TEXT,
    full_last_status TEXT NOT NULL DEFAULT 'never',
    full_last_message TEXT NOT NULL DEFAULT '',
    full_ok_at TEXT,
    incremental_last_at TEXT,
    incremental_last_status TEXT NOT NULL DEFAULT 'never',
    incremental_last_message TEXT NOT NULL DEFAULT '',
    cron_last_run_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS media_sync_entries (
    file_id TEXT NOT NULL PRIMARY KEY,
    source_rel TEXT NOT NULL,
    output_rel TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('video', 'image', 'data')),
    pickcode TEXT NOT NULL DEFAULT '',
    sha1 TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_media_sync_entries_output
    ON media_sync_entries (output_rel);

CREATE TABLE IF NOT EXISTS project_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    source TEXT NOT NULL DEFAULT 'system',
    message TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_project_logs_created
    ON project_logs (id DESC);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def utc_in(seconds: int) -> str:
    return (
        (datetime.now(timezone.utc) + timedelta(seconds=seconds))
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def init_db(db_path: str | Path) -> None:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.executescript(SCHEMA)
        columns = {
            row["name"] for row in conn.execute("PRAGMA table_info(libraries)")
        }
        for name, declaration in (
            ("image_extensions", "TEXT NOT NULL DEFAULT ''"),
            ("data_extensions", "TEXT NOT NULL DEFAULT ''"),
        ):
            if name not in columns:
                conn.execute(f"ALTER TABLE libraries ADD COLUMN {name} {declaration}")
        for table, additions in (
            (
                "media_sync_config",
                (("cron_expression", "TEXT NOT NULL DEFAULT ''"),),
            ),
            ("media_sync_state", (("cron_last_run_at", "TEXT"),)),
        ):
            table_columns = {
                row["name"] for row in conn.execute(f"PRAGMA table_info({table})")
            }
            for name, declaration in additions:
                if name not in table_columns:
                    conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {name} {declaration}"
                    )
        conn.execute("PRAGMA user_version = 8")
        conn.commit()
    finally:
        conn.close()
