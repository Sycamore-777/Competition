import unittest
from pathlib import Path
from unittest.mock import patch


FIXTURES = Path(__file__).resolve().parent / "fixtures"


class RealisticCdmScenarioTests(unittest.IsolatedAsyncioTestCase):
    def test_parser_extracts_ccsds_style_cdm_without_precleaned_fields(self):
        from app.agent.tools import _extract_cdm_from_text

        text = (FIXTURES / "realistic_cdm_high_risk.txt").read_text(encoding="utf-8")
        with patch("app.agent.tools._chat_completion_json", return_value=None):
            cdm = _extract_cdm_from_text(text, source="realistic_cdm_high_risk.pdf")

        self.assertEqual(cdm["message_id"], "CDM-20260614-042")
        self.assertEqual(cdm["conjunction_id"], "CONJ-20260614-LEO-042")
        self.assertEqual(cdm["primary_object_name"], "EARTH-OBS-7")
        self.assertEqual(cdm["secondary_object_name"], "CZ-2D DEB")
        self.assertEqual(cdm["primary_norad_id"], "48274")
        self.assertEqual(cdm["secondary_norad_id"], "30671")
        self.assertEqual(cdm["tca_utc"], "2026-06-14T09:32:10Z")
        self.assertEqual(cdm["miss_distance_m"], 482.0)
        self.assertEqual(cdm["relative_speed_mps"], 14210.0)
        self.assertEqual(cdm["collision_probability"], 0.0017)
        self.assertEqual(cdm["reference_frame"], "RTN")
        self.assertTrue(cdm["covariance_present"])
        self.assertNotIn("tle_sets", cdm)

    async def test_high_risk_realistic_text_drives_immediate_evade_recommendation(self):
        from app.agent.tools import AgentTools, _cdm_clean_to_fields, _extract_cdm_from_text

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "schema ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return None

        text = (FIXTURES / "realistic_cdm_high_risk.txt").read_text(encoding="utf-8")
        with patch("app.agent.tools._chat_completion_json", return_value=None):
            cdm = _extract_cdm_from_text(text, source="realistic_cdm_high_risk.pdf")
        fields = _cdm_clean_to_fields(cdm)

        recommendation = await AgentTools(db=None, client=FakeClient()).recommend_action(
            "task-realistic-high-risk",
            {"extracted_fields": {"fields": fields, "cdm_clean": cdm}},
        )

        self.assertEqual(recommendation["recommendation_type"], "immediate_evade")
        self.assertTrue(any(rule["rule_id"] == "R-001" for rule in recommendation["matched_rules"]))
        self.assertTrue(any(rule["rule_id"] == "R-003" for rule in recommendation["matched_rules"]))
        self.assertEqual(recommendation["validation_harness"]["summary"]["overall_status"], "partial")

    def test_low_quality_ocr_text_keeps_missing_probability_visible(self):
        from app.agent.tools import _extract_cdm_from_text

        text = (FIXTURES / "realistic_cdm_low_quality_multisource.txt").read_text(encoding="utf-8")
        with patch("app.agent.tools._chat_completion_json", return_value=None):
            cdm = _extract_cdm_from_text(text, source="low_quality_ocr.pdf")

        self.assertEqual(cdm["message_id"], "CDM-20260703-017")
        self.assertEqual(cdm["conjunction_id"], "CONJ-20260703-017")
        self.assertEqual(cdm["primary_norad_id"], "59001")
        self.assertEqual(cdm["secondary_norad_id"], "44120")
        self.assertEqual(cdm["miss_distance_m"], 1360.0)
        self.assertEqual(cdm["relative_speed_mps"], 7810.0)
        self.assertNotIn("collision_probability", cdm)
        self.assertFalse(cdm["covariance_present"])

    def test_operational_fixture_does_not_embed_unverified_tle(self):
        text = (FIXTURES / "realistic_cdm_high_risk.txt").read_text(encoding="utf-8")

        self.assertNotIn("\n1 48274", text)
        self.assertNotIn("\n2 48274", text)
        self.assertNotIn("\n1 30671", text)
        self.assertNotIn("\n2 30671", text)


if __name__ == "__main__":
    unittest.main()
