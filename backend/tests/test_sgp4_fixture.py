import sys
import unittest
from pathlib import Path

# 允许直接以脚本方式运行: `.venv\Scripts\python.exe tests\test_sgp4_fixture.py`
# 将 backend/ 目录加入 sys.path, 使 `app` 包可被导入
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agent.tools import _extract_tle_sets  # noqa: E402

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sgp4_conjunction_case.txt"


class Sgp4FixtureTests(unittest.TestCase):
    def setUp(self):
        self.text = FIXTURE_PATH.read_text(encoding="utf-8")
        self.tle_sets = _extract_tle_sets(self.text, source="fixture")

    def test_extracts_two_tle_sets(self):
        self.assertEqual(len(self.tle_sets), 2)
        self.assertIn("30671", self.tle_sets)
        self.assertIn("43210", self.tle_sets)

    def test_primary_tle_format_and_norad(self):
        primary = self.tle_sets["30671"]
        self.assertEqual(primary["source"], "fixture")
        self.assertEqual(primary["object_name"], "FENGYUN-1C-DEB")
        self.assertTrue(primary["line1"].startswith("1 30671"))
        self.assertTrue(primary["line2"].startswith("2 30671"))

    def test_secondary_tle_format_and_norad(self):
        secondary = self.tle_sets["43210"]
        self.assertEqual(secondary["source"], "fixture")
        self.assertEqual(secondary["object_name"], "TEST-SAT-A")
        self.assertTrue(secondary["line1"].startswith("1 43210"))
        self.assertTrue(secondary["line2"].startswith("2 43210"))

    def test_tle_lines_pass_regex(self):
        import re

        line1_re = re.compile(r"^1\s+(\d{5})[A-Z]?\s+.+")
        line2_re = re.compile(r"^2\s+(\d{5})\s+.+")
        for norad_id, tle in self.tle_sets.items():
            m1 = line1_re.match(tle["line1"])
            m2 = line2_re.match(tle["line2"])
            self.assertIsNotNone(m1, f"line1 of {norad_id} should match TLE regex")
            self.assertIsNotNone(m2, f"line2 of {norad_id} should match TLE regex")
            self.assertEqual(m1.group(1), norad_id)
            self.assertEqual(m2.group(1), norad_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
