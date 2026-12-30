from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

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
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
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
    rows = conn.execute(
        "SELECT * FROM download_jobs WHERE status IN ('pending','retry') "
        "ORDER BY id LIMIT ?", (limit,)
    ).fetchall()
    ids = [row["id"] for row in rows]
    if ids:
        conn.executemany(
            "UPDATE download_jobs SET status='running', attempts=attempts+1, "
            "updated_at=CURRENT_TIMESTAMP WHERE id=?",
            [(job_id,) for job_id in ids],
        )
    conn.commit()
    return rows

def finish_job(conn: sqlite3.Connection, job_id: int, output_path: str) -> None:
    conn.execute(
        "UPDATE download_jobs SET status='completed', output_path=?, error=NULL, "
        "updated_at=CURRENT_TIMESTAMP WHERE id=?", (output_path, job_id)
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
