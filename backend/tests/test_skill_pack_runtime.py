import unittest


class SkillPackRuntimeTests(unittest.TestCase):
    def test_collision_warning_skill_pack_exposes_official_pack_parts(self):
        from app.agent.skill_pack import load_collision_warning_skill_pack

        pack = load_collision_warning_skill_pack()

        self.assertEqual(pack.metadata["name"], "collision-warning-cdm")
        self.assertIn("description", pack.metadata)
        self.assertIn("解析空间碰撞预警 CDM", pack.skill_instructions)
        self.assertEqual(pack.domain_skill.profile_id, "collision-warning/cdm-v1")
        self.assertIn("mineru.parse_pdf", pack.tool_contracts)
        self.assertIn("validation.run_checks", pack.tool_contracts)
        self.assertIn("missing_fields", pack.recovery_policy)
        self.assertGreaterEqual(len(pack.examples), 2)

        summary = pack.summary()
        self.assertEqual(summary["pack_id"], "collision-warning-cdm")
        self.assertEqual(summary["skill_profile"]["profile_id"], "collision-warning/cdm-v1")
        self.assertIn("mineru.parse_pdf", summary["tool_contracts"])

    def test_agent_tools_attaches_skill_pack_to_recommendation(self):
        from app.agent.skill_pack import load_collision_warning_skill_pack
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return None

        pack = load_collision_warning_skill_pack()
        tools = AgentTools(db=None, client=FakeClient(), skill_pack=pack)
        context = {
            "extracted_fields": {
                "fields": [
                    {"name": "碰撞概率", "value": 0.0002, "unit": ""},
                    {"name": "最小距离", "value": 842.5, "unit": "m"},
                ],
                "cdm_clean": {
                    "primary_object_name": "SAT-A",
                    "secondary_object_name": "DEBRIS-B",
                    "tca_utc": "2026-04-23T11:45:00Z",
                    "miss_distance_m": 842.5,
                    "collision_probability": 0.0002,
                },
            },
            "parsed_document": {},
        }

        recommendation = self.loop.run_until_complete(tools.recommend_action("task-pack", context))

        self.assertEqual(recommendation["skill_pack"]["pack_id"], "collision-warning-cdm")
        self.assertEqual(recommendation["skill_profile"]["profile_id"], "collision-warning/cdm-v1")
        self.assertIn("validation_harness", recommendation)

    def setUp(self):
        import asyncio

        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

    def tearDown(self):
        self.loop.close()


if __name__ == "__main__":
    unittest.main()
