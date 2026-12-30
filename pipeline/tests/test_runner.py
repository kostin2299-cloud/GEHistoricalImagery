import unittest
from pathlib import Path

from pipeline.runner import build_availability_args, build_dump_args, _parse_imagery_date

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "availability_command": "/opt/GEHistoricalImagery",
            "dump_command": "/opt/GEHistoricalImagery",
            "min_date": "2026/11/01",
            "max_date": "2026/11/30",
            "zoom": 16,
            "parallel": 2,
        }
        self.area = {
            "id": "san-diego",
            "lower_left": "32.5,-117.1",
            "upper_right": "33.1,-116.0",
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
        self.assertEqual(_parse_imagery_date([2026, 11, 15]), "2026/11/15")
        self.assertIsNone(_parse_imagery_date("not-a-date"))

if __name__ == "__main__":
    unittest.main()
