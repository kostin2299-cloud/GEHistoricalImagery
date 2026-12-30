from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS discovery_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id TEXT NOT NULL,
    area_name TEXT NOT NULL,
    provider TEXT NOT NULL,
    min_date TEXT NOT NULL,
    max_date TEXT NOT NULL,
    geojson_path TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(area_id, provider, min_date, max_date)
);
CREATE TABLE IF NOT EXISTS download_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    area_id TEXT NOT NULL,
    area_name TEXT NOT NULL,
    provider TEXT NOT NULL,
    imagery_date TEXT NOT NULL,
    region_key TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    output_path TEXT,
    downloaded_tiles INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(provider, area_id, imagery_date, region_key)
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON download_jobs(status, id);
"""

def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(download_jobs)")}
    if "downloaded_tiles" not in columns:
        conn.execute("ALTER TABLE download_jobs ADD COLUMN downloaded_tiles INTEGER NOT NULL DEFAULT 0")
        conn.commit()
    return conn

def enqueue_job(conn: sqlite3.Connection, *, area_id: str, area_name: str,
                provider: str, imagery_date: str, region_key: str,
                payload_json: str) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO download_jobs
        (area_id, area_name, provider, imagery_date, region_key, payload_json)
        VALUES (?, ?, ?, ?, ?, ?)""",
        (area_id, area_name, provider, imagery_date, region_key, payload_json),
    )

def claim_jobs(conn: sqlite3.Connection, limit: int = 1) -> list[sqlite3.Row]:
    if limit < 1:
        raise ValueError("limit must be at least 1")
    conn.commit()
    conn.execute("BEGIN IMMEDIATE")
    rows = conn.execute(
        "SELECT * FROM download_jobs WHERE status IN ('pending','retry') ORDER BY id LIMIT ?",
        (limit,),
    ).fetchall()
    if rows:
        conn.executemany(
            "UPDATE download_jobs SET status='running', attempts=attempts+1, "
            "updated_at=CURRENT_TIMESTAMP WHERE id=?",
            [(row["id"],) for row in rows],
        )
    conn.commit()
    return rows

def finish_job(conn: sqlite3.Connection, job_id: int, output_path: str,
               downloaded_tiles: int = 1) -> None:
    status = "completed" if downloaded_tiles > 0 else "no_data"
    conn.execute(
        "UPDATE download_jobs SET status=?, output_path=?, downloaded_tiles=?, error=NULL, "
        "updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (status, output_path, downloaded_tiles, job_id),
    )
    conn.commit()

def fail_job(conn: sqlite3.Connection, job_id: int, error: str, max_attempts: int = 5) -> None:
    row = conn.execute("SELECT attempts FROM download_jobs WHERE id=?", (job_id,)).fetchone()
    status = "retry" if row and row["attempts"] < max_attempts else "failed"
    conn.execute(
        "UPDATE download_jobs SET status=?, error=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (status, error[:4000], job_id),
    )
    conn.commit()

def recover_stale_jobs(conn: sqlite3.Connection, older_than_minutes: int = 60) -> int:
    cursor = conn.execute(
        """UPDATE download_jobs SET status='retry', error='Recovered after interrupted worker',
        updated_at=CURRENT_TIMESTAMP
        WHERE status='running' AND updated_at < datetime('now', ?)""",
        (f"-{older_than_minutes} minutes",),
    )
    conn.commit()
    return cursor.rowcount
