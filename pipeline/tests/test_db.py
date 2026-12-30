import tempfile
import unittest
from pathlib import Path

from pipeline.db import connect, enqueue_job, claim_jobs, finish_job, fail_job

class QueueTests(unittest.TestCase):
    def test_idempotent_enqueue_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.sqlite"
            with connect(db) as conn:
                kwargs = dict(area_id="a", area_name="Area", provider="Keyhole",
                              imagery_date="2026-11-15", region_key="tile-1",
                              payload_json="{}")
                enqueue_job(conn, **kwargs)
                enqueue_job(conn, **kwargs)
                jobs = claim_jobs(conn, 1)
                self.assertEqual(len(jobs), 1)
                finish_job(conn, jobs[0]["id"], "/tmp/tile.tif")
                row = conn.execute("SELECT status FROM download_jobs").fetchone()
                self.assertEqual(row["status"], "completed")

    def test_retry_then_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with connect(Path(tmp) / "test.sqlite") as conn:
                enqueue_job(conn, area_id="a", area_name="Area", provider="Wayback",
                            imagery_date="2026-11-15", region_key="tile-2",
                            payload_json="{}")
                job = claim_jobs(conn, 1)[0]
                fail_job(conn, job["id"], "network error", max_attempts=2)
                row = conn.execute("SELECT status FROM download_jobs").fetchone()
                self.assertEqual(row["status"], "retry")

if __name__ == "__main__":
    unittest.main()
