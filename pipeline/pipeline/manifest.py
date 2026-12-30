from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

FIELDS = [
    "job_id", "area_id", "area_name", "provider", "imagery_date",
    "region_key", "status", "attempts", "downloaded_tiles", "output_path", "error"
]

def export_manifest(db_path: str, output_path: str) -> int:
    db = Path(db_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn, out.open("w", newline="", encoding="utf-8-sig") as fp:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT id AS job_id, area_id, area_name, provider, imagery_date,
            region_key, status, attempts, downloaded_tiles, output_path, error
            FROM download_jobs ORDER BY area_name, imagery_date, provider"""
        ).fetchall()
        writer = csv.DictWriter(fp, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(dict(row) for row in rows)
    return len(rows)
