import json
import tempfile
import unittest
from pathlib import Path

from pipeline.db import connect
from pipeline.runner import (
    build_availability_args, build_dump_args, _parse_imagery_date,
    enqueue_geojson_dates,
)

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "availability_command": "/opt/GEHistoricalImagery",
            "dump_command": "/opt/GEHistoricalImagery",
            "min_date": "2024/01/01",
            "max_date": "2026/12/30",
            "zoom": 18,
            "parallel": 2,
        }
        self.area = {
            "id": "san-diego-pilot",
            "name": "San Diego pilot",
            "lower_left": "32.7150,-117.1650",
            "upper_right": "32.7200,-117.1580",
        }

    def test_availability_arguments_match_upstream_cli(self):
        args = build_availability_args(self.config, self.area, "TM", Path("/tmp/availability.geojson"))
        self.assertIn("--parallel", args)
        self.assertIn("--provider", args)
        self.assertIn("TM", args)
        self.assertIn("-q", args)
        self.assertNotIn("--quiet", args)
        self.assertNotIn("--concurrent-download", args)

    def test_dump_uses_exact_capture_date(self):
        payload = {"area": self.area, "provider": "Wayback", "imagery_date": "2026/11/15"}
        args = build_dump_args(self.config, payload, Path("/tmp/tiles"), Path("/tmp/dump.sqlite"))
        self.assertIn("Exact", args)
        self.assertIn("--dump-db", args)
        self.assertIn("Wayback", args)

    def test_geojson_date_normalization(self):
        self.assertEqual(_parse_imagery_date("2026-11-15"), "2026/11/15")
        self.assertEqual(_parse_imagery_date("2026-11-15T00:00:00Z"), "2026/11/15")
        self.assertEqual(_parse_imagery_date([2026, 11, 15]), "2026/11/15")
        self.assertIsNone(_parse_imagery_date("not-a-date"))

    def test_pilot_can_limit_to_latest_date_without_changing_full_scan_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            geojson = Path(tmp) / "availability.geojson"
            geojson.write_text(json.dumps({
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"image_date": [2024, 5, 1]}},
                    {"type": "Feature", "properties": {"image_date": [2025, 8, 2]}},
                    {"type": "Feature", "properties": {"image_date": [2026, 3, 3]}},
                ],
            }))
            with connect(Path(tmp) / "pipeline.sqlite") as conn:
                count = enqueue_geojson_dates(conn, geojson, self.area, "TM", max_dates=1)
                self.assertEqual(count, 1)
                row = conn.execute("SELECT imagery_date FROM download_jobs").fetchone()
                self.assertEqual(row["imagery_date"], "2026/03/03")

    def test_missing_aoi_geometry_is_rejected(self):
        with self.assertRaises(ValueError):
            build_availability_args(self.config, {"id": "bad"}, "TM", Path("/tmp/out.geojson"))

if __name__ == "__main__":
    unittest.main()
