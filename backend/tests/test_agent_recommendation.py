import unittest
import importlib.util
from pathlib import Path
from unittest.mock import patch
from importlib.util import find_spec


TEST_TLE_SETS = {
    "30671": {
        "line1": "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
        "line2": "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660",
        "source": "test",
    },
    "43210": {
        "line1": "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
        "line2": "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663",
        "source": "test",
    },
}


class AgentRecommendationTests(unittest.IsolatedAsyncioTestCase):
    async def test_plugin_unavailable_status_is_written_in_chinese(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return {
                    "_plugin_status": "unavailable",
                    "_plugin_error": "All connection attempts failed",
                }

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        tools = AgentTools(db=None, client=FakeClient())
        recommendation = await tools.recommend_action(
            "task-1",
            {
                "extracted_fields": {
                    "fields": [
                        {"name": "事件编号", "value": "CDM-1", "unit": ""},
                        {"name": "主目标 NORAD", "value": "30671", "unit": ""},
                        {"name": "副目标 NORAD", "value": "43210", "unit": ""},
                        {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": ""},
                        {"name": "最小距离", "value": 842.5, "unit": "m"},
                        {"name": "碰撞概率", "value": 0.00018, "unit": ""},
                    ],
                    "cdm_clean": {
                        "message_id": "CDM-1",
                        "primary_norad_id": "30671",
                        "secondary_norad_id": "43210",
                        "tca_utc": "2026-04-23T11:45:00Z",
                        "tle_sets": TEST_TLE_SETS,
                    },
                }
            },
        )

        self.assertEqual(recommendation["plugin_status"], "unavailable")
        self.assertEqual(recommendation["plugin_status_label"], "不可用")
        self.assertIn("物理校验插件不可用", recommendation["reasoning"])
        self.assertIn("连接失败或服务未启动", recommendation["reasoning"])
        self.assertNotIn("unavailable", recommendation["reasoning"])
        self.assertEqual(recommendation["validation_harness"]["summary"]["overall_status"], "degraded")

    async def test_rule_based_recommendation_does_not_use_mock_values(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return None

            async def plugin_disposal(self, task_id, payload):
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        tools = AgentTools(db=None, client=FakeClient())
        recommendation = await tools.recommend_action(
            "task-2",
            {
                "extracted_fields": {
                    "fields": [
                        {"name": "最小距离", "value": 842.5, "unit": "m"},
                        {"name": "碰撞概率", "value": 0.00018, "unit": ""},
                    ],
                    "cdm_clean": {"tle_sets": TEST_TLE_SETS},
                }
            },
        )

        self.assertEqual(recommendation["recommendation_type"], "orbit_maintain")
        self.assertIn("842.5 m", recommendation["reasoning"])
        self.assertIn("1.80e-04", recommendation["reasoning"])
        self.assertNotIn("0.342", recommendation["reasoning"])
        self.assertNotIn("1.87e-3", recommendation["reasoning"])

    async def test_plugin_payload_uses_chinese_norad_fields(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            def __init__(self):
                self.plugin_payload = None

            async def validate_cdm(self, cdm_clean):
                return None

            async def plugin_disposal(self, task_id, payload):
                self.plugin_payload = payload
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        client = FakeClient()
        tools = AgentTools(db=None, client=client)
        await tools.recommend_action(
            "task-3",
            {
                "extracted_fields": {
                    "fields": [
                        {"name": "事件编号", "value": "CDM-20260423-001", "unit": ""},
                        {"name": "主目标 NORAD", "value": "30671", "unit": ""},
                        {"name": "副目标 NORAD", "value": "43210", "unit": ""},
                        {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": ""},
                        {"name": "最小距离", "value": 842.5, "unit": "m"},
                        {"name": "碰撞概率", "value": 0.00018, "unit": ""},
                    ],
                    "cdm_clean": {"tle_sets": TEST_TLE_SETS},
                }
            },
        )

        self.assertEqual(client.plugin_payload["conjunction_id"], "CDM-20260423-001")
        self.assertEqual(client.plugin_payload["primary_norad_id"], "30671")
        self.assertEqual(client.plugin_payload["secondary_norad_id"], "43210")
        self.assertEqual(client.plugin_payload["tca_utc"], "2026-04-23T11:45:00Z")

    async def test_plugin_payload_includes_user_provided_tle_sets(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            def __init__(self):
                self.plugin_payload = None

            async def validate_cdm(self, cdm_clean):
                return None

            async def plugin_disposal(self, task_id, payload):
                self.plugin_payload = payload
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        cdm_clean = {
            "primary_norad_id": "30671",
            "secondary_norad_id": "43210",
            "tca_utc": "2026-04-23T11:45:00Z",
            "miss_distance_m": 842.5,
            "collision_probability": 0.00018,
            "tle_sets": {
                "30671": {
                    "line1": "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                    "line2": "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660",
                    "source": "chat-input.txt",
                },
                "43210": {
                    "line1": "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                    "line2": "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663",
                    "source": "chat-input.txt",
                },
            },
        }
        client = FakeClient()
        await AgentTools(db=None, client=client).recommend_action(
            "task-tle-payload",
            {"extracted_fields": {"fields": [], "cdm_clean": cdm_clean}},
        )

        self.assertIn("tles", client.plugin_payload)
        self.assertEqual(client.plugin_payload["tles"]["30671"]["line1"], cdm_clean["tle_sets"]["30671"]["line1"])
        self.assertEqual(client.plugin_payload["tles"]["43210"]["line2"], cdm_clean["tle_sets"]["43210"]["line2"])

    async def test_validator_manual_review_does_not_override_complete_local_risk_fields(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return {
                    "_plugin_status": "failed",
                    "_plugin_error": "Error code: 401 - Api key is invalid",
                }

            async def post(self, path, task_id, payload):
                return {
                    "recommendation_type": "manual_review",
                    "confidence": 0.45,
                    "reasoning": "碰撞概率 未知，最小距离 未知。关键风险字段不足，建议人工复核。",
                    "matched_rules": [],
                    "manual_review_required": True,
                    "manual_review_reason": "缺少碰撞概率或最小距离",
                }

        tools = AgentTools(db=None, client=FakeClient())
        fields = [
            {"name": "最小距离", "value": 842.5, "unit": "m"},
            {"name": "碰撞概率", "value": 0.00018, "unit": ""},
        ]

        recommendation = await tools.recommend_action(
            "task-complete-fields",
            {
                "extracted_fields": {
                    "fields": fields,
                    "cdm_clean": {
                        "miss_distance_m": 842.5,
                        "collision_probability": 0.00018,
                    },
                }
            },
        )

        self.assertEqual(recommendation["recommendation_type"], "orbit_maintain")
        self.assertFalse(recommendation["manual_review_required"])
        self.assertIsNone(recommendation["manual_review_reason"])
        self.assertIn("842.5 m", recommendation["reasoning"])
        self.assertIn("1.80e-04", recommendation["reasoning"])

    async def test_cdm_clean_supplies_risk_fields_when_extracted_field_list_is_degraded(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        tools = AgentTools(db=None, client=FakeClient())

        recommendation = await tools.recommend_action(
            "task-cdm-clean",
            {
                "extracted_fields": {
                    "fields": [],
                    "cdm_clean": {
                        "miss_distance_m": 842.5,
                        "collision_probability": 0.00018,
                    },
                }
            },
        )

        self.assertEqual(recommendation["recommendation_type"], "orbit_maintain")
        self.assertFalse(recommendation["manual_review_required"])

    async def test_missing_risk_fields_returns_data_insufficient_without_manual_review(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return None

            async def plugin_disposal(self, task_id, payload):
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        recommendation = await AgentTools(db=None, client=FakeClient()).recommend_action(
            "task-insufficient",
            {
                "extracted_fields": {
                    "fields": [
                        {"name": "事件编号", "value": "CDM-20260423-001", "unit": ""},
                        {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": ""},
                    ],
                    "cdm_clean": {
                        "message_id": "CDM-20260423-001",
                        "tca_utc": "2026-04-23T11:45:00Z",
                    },
                }
            },
        )

        self.assertEqual(recommendation["recommendation_type"], "data_insufficient")
        self.assertFalse(recommendation["manual_review_required"])
        self.assertIsNone(recommendation["manual_review_reason"])
        self.assertIn("缺少碰撞概率或最小距离", recommendation["reasoning"])

    async def test_plugin_physics_conflict_reconciles_final_conclusion(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return {
                    "_plugin_status": "completed",
                    "analysis_report": "综合结论: 数据冲突\n用户 TLE 推算结果与 CDM 差异显著。",
                    "final_suggestion": "数据冲突",
                    "physics_check": {
                        "status": "conflict",
                        "external_miss_distance_m": 842.5,
                        "calc_miss_distance_m": 4245117.21,
                        "distance_delta_m": 4244274.71,
                        "distance_ratio": 5038.71,
                        "external_tca_utc": "2026-04-23T11:45:00Z",
                        "calc_tca_utc": "2026-04-23T11:35:00Z",
                        "tca_delta_seconds": 600,
                        "message": "用户 TLE SGP4 与外部 CDM 差异显著。",
                    },
                }

            async def post(self, path, task_id, payload):
                raise RuntimeError("validator unavailable")

        tools = AgentTools(db=None, client=FakeClient())
        recommendation = await tools.recommend_action(
            "task-physics-conflict",
            {
                "extracted_fields": {
                    "fields": [
                        {"name": "主目标 NORAD", "value": "30671", "unit": ""},
                        {"name": "副目标 NORAD", "value": "43210", "unit": ""},
                        {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": ""},
                        {"name": "最小距离", "value": 842.5, "unit": "m"},
                        {"name": "碰撞概率", "value": 0.00018, "unit": ""},
                    ],
                    "cdm_clean": {
                        "primary_norad_id": "30671",
                        "secondary_norad_id": "43210",
                        "tca_utc": "2026-04-23T11:45:00Z",
                        "miss_distance_m": 842.5,
                        "collision_probability": 0.00018,
                        "tle_sets": TEST_TLE_SETS,
                    },
                }
            },
        )

        self.assertEqual(recommendation["recommendation_type"], "data_conflict_review")
        self.assertFalse(recommendation["manual_review_required"])
        self.assertIn("物理校验与外部 CDM 差异显著", recommendation["reasoning"])
        self.assertEqual(recommendation["plugin_physics_check"]["status"], "conflict")
        self.assertTrue(any(rule["rule_id"] == "R-PHY-001" for rule in recommendation["matched_rules"]))

    def test_text_parser_extracts_user_tle_sets(self):
        from app.agent.tools import _extract_cdm_from_text

        text = """消息编号 CDM-20260423-001，交会事件编号 CONJ-20260423-001。
NORAD 编号为 30671 的空间碎片 FENGYUN-1C-DEB 与 NORAD 编号为 43210 的卫星 TEST-SAT-A 在 2026 年 4 月 23 日 11 时 45 分 00 秒 UTC 达到最近接近。
最近距离约为 842.5 米，碰撞概率为 0.00018，参考系为 RTN，包含协方差信息。
FENGYUN-1C-DEB
1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753
2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660
TEST-SAT-A
1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753
2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663
"""

        with patch("app.agent.tools._chat_completion_json", return_value=None):
            cdm = _extract_cdm_from_text(text, source="chat-input.txt")

        self.assertEqual(cdm["message_id"], "CDM-20260423-001")
        self.assertIn("tle_sets", cdm)
        self.assertEqual(cdm["tle_sets"]["30671"]["line1"].split()[1], "30671U")
        self.assertEqual(cdm["tle_sets"]["43210"]["line2"].split()[1], "43210")

    def test_text_parser_prefers_llm_cdm_extraction_prompt(self):
        from app.agent import prompts
        from app.agent.tools import _extract_cdm_from_text

        llm_cdm = {
            "message_id": "CDM-20990101-001",
            "conjunction_id": "CONJ-20990101-001",
            "primary_object_name": "LLM-PRIMARY",
            "secondary_object_name": "LLM-SECONDARY",
            "primary_norad_id": "12345",
            "secondary_norad_id": "23456",
            "tca_utc": "2099-01-01T00:00:00Z",
            "miss_distance_m": 42.0,
            "relative_speed_mps": 7000.0,
            "collision_probability": 0.0002,
            "reference_frame": "RTN",
            "covariance_present": True,
        }

        with patch("app.agent.tools._chat_completion_json", return_value=llm_cdm) as llm_call:
            cdm = _extract_cdm_from_text("这段文本故意不包含可被正则稳定抽取的全部字段。", source="chat-input.txt")

        self.assertEqual(cdm["message_id"], "CDM-20990101-001")
        self.assertEqual(cdm["_extractor_source"], "llm")
        messages = llm_call.call_args.args[0]
        self.assertEqual(messages[0]["content"], prompts.CDM_EXTRACTION_SYSTEM_PROMPT)
        self.assertIn("请抽取", messages[1]["content"])

    def test_text_parser_normalizes_llm_alias_keys_before_missing_field_check(self):
        from app.agent.tools import _cdm_clean_to_fields, _extract_cdm_from_text, _missing_cdm_key_fields

        llm_cdm = {
            "primary_object": "EARTH-OBS-7",
            "secondary_object": "CZ-2D DEB",
            "tca": "2026-06-14T09:32:10Z",
            "miss_distance": {"value": 0.482, "unit": "km"},
            "collision_probability": "1.70E-03",
        }

        with patch("app.agent.tools._chat_completion_json", return_value=llm_cdm):
            cdm = _extract_cdm_from_text("模型可读但正则不稳定的 PDF 文本片段", source="warning.pdf")

        field_map = {field["name"]: field["value"] for field in _cdm_clean_to_fields(cdm)}
        self.assertEqual(cdm["primary_object_name"], "EARTH-OBS-7")
        self.assertEqual(cdm["secondary_object_name"], "CZ-2D DEB")
        self.assertEqual(cdm["tca_utc"], "2026-06-14T09:32:10Z")
        self.assertEqual(cdm["miss_distance_m"], 482.0)
        self.assertEqual(cdm["collision_probability"], 0.0017)
        self.assertEqual(field_map["目标标识"], "EARTH-OBS-7")
        self.assertEqual(field_map["最小距离"], 482.0)
        self.assertEqual(_missing_cdm_key_fields(cdm), [])

    async def test_exact_text_input_physics_conflict_keeps_report_conclusion_consistent(self):
        if find_spec("sgp4") is None:
            self.skipTest("sgp4 optional dependency is not installed in this environment")

        from app.agent.report_builder import build_report
        from app.agent.tools import AgentTools, _cdm_clean_to_fields, _extract_cdm_from_text

        root = Path(__file__).resolve().parents[2]
        spec = importlib.util.spec_from_file_location(
            "collision_plugin_exact_text_test",
            root / "external" / "collision_agent_with_physics.py",
        )
        plugin = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(plugin)

        text = """空间碎片“FENGYUN-1C-DEB”与测试卫星“TEST-SAT-A”发生近距离交
会预警
2026 年 4 月 22 日，空间交会风险监测系统发布一则碰撞预警消息，消息编
号为 CDM-20260423-001，对应的交会事件编号为 CONJ-20260423-001。预警
显示，NOR AD 编号为 30671 的空间碎片 FENGYUN-1C-DEB 将与
NOR AD 编号为 43210 的卫星 TEST-SAT-A 在 2026 年 4 月 23 日 11 时 45
分 00 秒 UTC 达到最近接近时刻。两目标预计最近距离约为 842.5 米，相对速
度约为 14321.9 米/秒，计算得到的碰撞概率为 0.00018。本次风险评估采用 RTN
相对坐标参考系，且预警数据中包含协方差信息，说明该碰撞概率评估具备较高
的数据支撑可信度。"""

        original_think = plugin.BaseLLMAgent.think

        def fake_think(self, user_prompt):
            return {"final_suggestion": "继续观测", "confidence": 0.78, "commander_summary": "未提供 TLE，依据 CDM 字段完成判断"}

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                plugin_input = plugin.PluginInputSchema(task_id=task_id, log_id="exact-text", input=payload)
                result = await plugin.process_disposal_plugin(plugin_input)
                return result.model_dump()["data"]

            async def post(self, path, task_id, payload):
                raise RuntimeError("skip validator for deterministic local check")

        try:
            plugin.BaseLLMAgent.think = fake_think
            with patch("app.agent.tools._chat_completion_json", return_value=None):
                cdm = _extract_cdm_from_text(text, source="exact-user-input")
            fields = _cdm_clean_to_fields(cdm)
            recommendation = await AgentTools(db=None, client=FakeClient()).recommend_action(
                "task-exact-text",
                {
                    "parsed_document": {"cdm_clean": cdm},
                    "extracted_fields": {"fields": fields, "cdm_clean": cdm},
                },
            )
            report = build_report(
                task_id="task-exact-text",
                extracted_fields=fields,
                action_recommendation=recommendation,
                agent_trace={"plan_id": "exact-text", "tool_call_ids": ["parse", "extract", "recommend", "report"]},
                total_time_seconds=0,
            )
        finally:
            plugin.BaseLLMAgent.think = original_think

        self.assertEqual(cdm["message_id"], "CDM-20260423-001")
        self.assertEqual(cdm["conjunction_id"], "CONJ-20260423-001")
        self.assertEqual(cdm["miss_distance_m"], 842.5)
        self.assertEqual(cdm["collision_probability"], 0.00018)
        self.assertEqual(recommendation["plugin_physics_check"]["status"], "skipped")
        self.assertNotEqual(recommendation["plugin_final_suggestion"], "人工复核")
        self.assertEqual(recommendation["recommendation_type"], "orbit_maintain")
        self.assertEqual(report["summary"]["conclusion"], "轨道维持")
        self.assertIn("未执行 SGP4", report["report_markdown"])
        self.assertNotIn("最终建议: 人工复核", report["report_markdown"])


if __name__ == "__main__":
    unittest.main()
