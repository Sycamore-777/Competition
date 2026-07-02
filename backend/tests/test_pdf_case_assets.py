import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT.parent / "examples" / "pdf"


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

    def test_operational_pdf_case_text_fallback_extracts_required_cdm_fields(self):
        from app.agent.tools import _extract_cdm_from_text, _read_pdf_text_input_file

        path = PDF_DIR / "cdm_high_risk_operational_case.pdf"
        loaded = _read_pdf_text_input_file(
            {
                "original_name": path.name,
                "stored_path": str(path),
                "file_type": ".pdf",
            }
        )

        self.assertIsNotNone(loaded, "backend PDF text fallback requires pdfminer.six in the running Python env")
        source, text = loaded
        self.assertIn("CDM-20260614-042", text)

        with patch("app.agent.tools._chat_completion_json", return_value=None):
            cdm = _extract_cdm_from_text(text, source=source)

        self.assertEqual(cdm["primary_object_name"], "EARTH-OBS-7")
        self.assertEqual(cdm["secondary_object_name"], "CZ-2D DEB")
        self.assertEqual(cdm["tca_utc"], "2026-06-14T09:32:10Z")
        self.assertEqual(cdm["miss_distance_m"], 482.0)
        self.assertEqual(cdm["collision_probability"], 0.0017)


if __name__ == "__main__":
    unittest.main()
