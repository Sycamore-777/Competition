import importlib.util
import asyncio
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from importlib.util import find_spec


ROOT = Path(__file__).resolve().parents[2]


def load_module(path: Path, name: str):
    if path.name == "collision_agent_with_physics.py" and find_spec("sgp4") is None:
        raise unittest.SkipTest("sgp4 optional dependency is not installed in this environment")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ExternalServiceStartupTests(unittest.TestCase):
    def test_project_env_loader_reads_backend_env_file(self):
        module = load_module(ROOT / "external" / "config_loader.py", "external_config_loader_test")

        env_file = ROOT / "backend" / "tests" / "fixtures" / "env-loader.env"
        with patch.dict(os.environ, {}, clear=True):
            loaded = module.load_env_file(env_file)
            self.assertTrue(loaded)
            self.assertEqual(os.environ["OPENAI_API_KEY"], "sk-from-file")
            self.assertEqual(os.environ["OPENAI_BASE_URL"], "https://example.test/v1")
            self.assertEqual(os.environ["OPENAI_MODEL"], "test-model")

    def test_backend_requirements_include_external_plugin_runtime_dependencies(self):
        requirements = (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8").lower()

        self.assertIn("openai", requirements)
        self.assertIn("sgp4", requirements)

    def test_physics_plugin_flags_large_sgp4_cdm_disagreement(self):
        module = load_module(ROOT / "external" / "collision_agent_with_physics.py", "collision_plugin_conflict_test")
        cdm = {
            "primary_norad_id": "30671",
            "secondary_norad_id": "43210",
            "tca_utc": "2026-04-23T11:45:00Z",
            "miss_distance": 842.5,
            "miss_distance_unit": "m",
            "collision_probability": 0.00018,
            "tles": {
                "30671": {
                    "line1": "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                    "line2": "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660",
                },
                "43210": {
                    "line1": "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                    "line2": "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663",
                },
            },
        }
        calc = module.calculate_dynamic_closest_distance("30671", "43210", cdm["tca_utc"], cdm["tles"])

        check = module.assess_physics_consistency(cdm, calc)

        self.assertEqual(round(calc["calc_miss_distance_m"], 2), 4245117.21)
        self.assertEqual(check["status"], "conflict")
        self.assertGreater(check["distance_ratio"], 1000)
        self.assertEqual(check["tca_delta_seconds"], 600)
        self.assertEqual(check["tle_source"], "用户输入 TLE")

    def test_physics_plugin_skips_sgp4_when_user_tle_missing(self):
        module = load_module(ROOT / "external" / "collision_agent_with_physics.py", "collision_plugin_skip_test")
        cdm = {
            "conjunction_id": "CONJ-20260423-001",
            "primary_norad_id": "30671",
            "secondary_norad_id": "43210",
            "tca_utc": "2026-04-23T11:45:00Z",
            "miss_distance": 842.5,
            "miss_distance_unit": "m",
            "collision_probability": 0.00018,
        }

        def fail_if_sgp4_started(*args, **kwargs):
            raise AssertionError("SGP4 should not run without complete user-provided TLE")

        def fake_think(self, user_prompt):
            return {"final_suggestion": "继续观测", "confidence": 0.78, "commander_summary": "基于 CDM 字段继续分析"}

        async def run_plugin():
            payload = module.PluginInputSchema(task_id="task-no-tle", log_id="log-test", input=cdm)
            return await module.process_disposal_plugin(payload)

        original_calculate = module.calculate_dynamic_closest_distance
        original_think = module.BaseLLMAgent.think
        try:
            module.calculate_dynamic_closest_distance = fail_if_sgp4_started
            module.BaseLLMAgent.think = fake_think
            result = asyncio.run(run_plugin())
        finally:
            module.calculate_dynamic_closest_distance = original_calculate
            module.BaseLLMAgent.think = original_think

        payload = result.model_dump()
        data = payload["data"]
        self.assertEqual(payload["code"], 200)
        self.assertEqual(data["physics_check"]["status"], "skipped")
        self.assertEqual(data["physics_check"]["message"], "用户未提供完整 TLE，未执行 SGP4 物理校验。")
        self.assertNotEqual(data["final_suggestion"], "人工复核")
        self.assertNotIn("计算所得最小距离", data["analysis_report"])

    def test_physics_plugin_enforces_review_when_llm_disagrees_with_conflict(self):
        module = load_module(ROOT / "external" / "collision_agent_with_physics.py", "collision_plugin_entry_conflict_test")
        original_think = module.BaseLLMAgent.think

        def fake_think(self, user_prompt):
            if self.name == "风险评估智能体":
                return {
                    "risk_level": "CRITICAL",
                    "reasoning": "外部 CDM 高风险，用户 TLE SGP4 距离很远。",
                    "hit_rules": ["external_cdm"],
                }
            if self.name == "约束核查智能体":
                return {"is_maneuverable": True, "opinion": "可机动"}
            if self.name == "策略匹配智能体":
                return {"strategy": "CONTINUE_OBSERVE", "reasoning": "用户 TLE SGP4 显示距离较远"}
            return {"final_suggestion": "继续观测", "confidence": 0.93, "commander_summary": "按用户 TLE SGP4 继续观测"}

        async def run_plugin():
            payload = module.PluginInputSchema(
                task_id="task-plugin-conflict",
                log_id="log-test",
                input={
                    "conjunction_id": "CONJ-20260423-001",
                    "primary_norad_id": "30671",
                    "secondary_norad_id": "43210",
                    "tca_utc": "2026-04-23T11:45:00Z",
                    "miss_distance": 842.5,
                    "miss_distance_unit": "m",
                    "collision_probability": 0.00018,
                    "tles": {
                        "30671": {
                            "line1": "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                            "line2": "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660",
                        },
                        "43210": {
                            "line1": "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
                            "line2": "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663",
                        },
                    },
                },
            )
            return await module.process_disposal_plugin(payload)

        try:
            module.BaseLLMAgent.think = fake_think
            result = asyncio.run(run_plugin())
        finally:
            module.BaseLLMAgent.think = original_think

        payload = result.model_dump()
        data = payload["data"]
        self.assertEqual(payload["code"], 200)
        self.assertEqual(data["physics_check"]["status"], "conflict")
        self.assertEqual(data["final_suggestion"], "数据冲突")
        self.assertEqual(data["confidence"], 0.6)
        self.assertIn("综合结论: 数据冲突", data["analysis_report"])


if __name__ == "__main__":
    unittest.main()
