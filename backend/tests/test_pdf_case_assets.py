import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT.parent / "output" / "pdf"


class PdfCaseAssetTests(unittest.TestCase):
    def test_operational_pdf_cases_exist_for_manual_competition_testing(self):
        expected = [
            PDF_DIR / "cdm_high_risk_operational_case.pdf",
            PDF_DIR / "cdm_low_quality_missing_probability_case.pdf",
            PDF_DIR / "cdm_sgp4_consistent_reference_case.pdf",
        ]

        for path in expected:
            self.assertTrue(path.exists(), f"{path} should exist")
            self.assertGreater(path.stat().st_size, 1500)
            self.assertEqual(path.read_bytes()[:4], b"%PDF")


if __name__ == "__main__":
    unittest.main()
