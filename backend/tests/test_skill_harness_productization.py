import json
import unittest
from pathlib import Path


class SkillHarnessProductizationTests(unittest.IsolatedAsyncioTestCase):
    def test_skill_profile_can_reconfigure_risk_thresholds(self):
        from app.agent.domain_skill import CollisionWarningSkill
        from app.agent.tools import _rule_based_recommendation

        root = Path(__file__).resolve().parents[1] / "app" / "agent" / "skills" / "collision_warning_v1.json"
        profile = json.loads(root.read_text(encoding="utf-8"))
        profile["risk_policy"]["thresholds"]["warning_probability"] = 0.0005
        profile["risk_policy"]["thresholds"]["warning_distance_m"] = 500

        skill = CollisionWarningSkill(profile)

        fields = [
            {"name": "碰撞概率", "value": 0.00018, "unit": ""},
            {"name": "最小距离", "value": 842.5, "unit": "m"},
        ]
        recommendation = _rule_based_recommendation(fields, skill)

        self.assertEqual(recommendation["recommendation_type"], "continue_observe")
        self.assertEqual(recommendation["matched_rules"], [])

    async def test_validation_harness_exposes_schema_and_sgp4_runs(self):
        from app.agent.domain_skill import load_collision_warning_skill
        from app.agent.validation_harness import ValidationHarness

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return {
                    "_plugin_status": "completed",
                    "analysis_report": "SGP4 校验完成",
                    "physics_check": {
                        "status": "conflict",
                        "distance_delta_m": 4244274.71,
                        "tca_delta_seconds": 600,
                        "message": "用户 TLE SGP4 与外部 CDM 差异显著。",
                    },
                }

        skill = load_collision_warning_skill()
        fields = [
            {"name": "主目标 NORAD", "value": "30671", "unit": ""},
            {"name": "副目标 NORAD", "value": "43210", "unit": ""},
            {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": ""},
            {"name": "最小距离", "value": 842.5, "unit": "m"},
            {"name": "碰撞概率", "value": 0.00018, "unit": ""},
        ]
        report = await ValidationHarness(FakeClient(), skill).run(
            "task-harness",
            {
                "tle_sets": {
                    "30671": {
                        "line1": "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                        "line2": "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660",
                    },
                    "43210": {
                        "line1": "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                        "line2": "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663",
                    },
                }
            },
            fields,
        )

        self.assertEqual([run["check_id"] for run in report["runs"]], ["cdm_schema", "sgp4_physics"])
        self.assertEqual(report["runs"][0]["status"], "passed")
        self.assertEqual(report["runs"][1]["status"], "conflict")
        self.assertEqual(report["summary"]["overall_status"], "conflict")


if __name__ == "__main__":
    unittest.main()
