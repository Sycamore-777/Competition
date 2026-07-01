import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app.config import Settings


class ConfigSimplificationTests(unittest.TestCase):
    def test_openai_settings_are_the_single_llm_provider_contract(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = Settings(_env_file=None)

        self.assertEqual(settings.OPENAI_BASE_URL, "https://api.siliconflow.cn/v1")
        self.assertEqual(settings.OPENAI_MODEL, "Qwen/Qwen3-8B")
        self.assertEqual(settings.INTERNAL_API_BASE_URL, "http://127.0.0.1:9000")
        self.assertEqual(settings.COLLAB_API_BASE_URL, "http://127.0.0.1:9000/internal")
        self.assertFalse(hasattr(settings, "LLM_API_KEY_ENV"))
        self.assertFalse(hasattr(settings, "LLM_BASE_URL"))
        self.assertFalse(hasattr(settings, "LLM_MODEL"))

    def test_agent_planner_ignores_legacy_llm_api_key_env(self):
        from app.agent import planner

        captured: dict[str, str] = {}

        def fake_chat_plan(self, task_context, api_key):
            captured["api_key"] = api_key
            return {"goal": "ok", "steps": [], "manual_review_policy": {}}

        sentinel = object()
        old_legacy_attr = planner.settings.__dict__.get("LLM_API_KEY_ENV", sentinel)
        planner.settings.__dict__["LLM_API_KEY_ENV"] = "LEGACY_KEY"
        try:
            with (
                patch.dict(os.environ, {"LEGACY_KEY": "sk-legacy"}, clear=True),
                patch.object(planner.settings, "OPENAI_API_KEY", "sk-openai-compatible"),
                patch.object(planner.settings, "OPENAI_MODEL", "test-model"),
                patch.object(planner.AgentPlanner, "_chat_completions_plan", fake_chat_plan),
            ):
                result = planner.AgentPlanner()._try_llm_plan({})
        finally:
            if old_legacy_attr is sentinel:
                planner.settings.__dict__.pop("LLM_API_KEY_ENV", None)
            else:
                planner.settings.__dict__["LLM_API_KEY_ENV"] = old_legacy_attr

        self.assertEqual(result["goal"], "ok")
        self.assertEqual(captured["api_key"], "sk-openai-compatible")

    def test_cdm_llm_config_falls_back_to_unified_openai_env(self):
        module_path = Path(__file__).resolve().parents[2] / "external" / "cdm-app" / "ext_llm.py"
        spec = importlib.util.spec_from_file_location("cdm_ext_llm_test", module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None

        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "sk-test",
                "OPENAI_BASE_URL": "https://example.test/v1",
                "OPENAI_MODEL": "test-model",
            },
            clear=True,
        ):
            spec.loader.exec_module(module)

        self.assertEqual(module.get_llm_config()["api_key"], "sk-test")
        self.assertEqual(module.get_llm_config()["base_url"], "https://example.test/v1")
        self.assertEqual(module.get_llm_config()["model"], "test-model")

    def test_cdm_llm_config_ignores_provider_specific_api_keys(self):
        module_path = Path(__file__).resolve().parents[2] / "external" / "cdm-app" / "ext_llm.py"
        spec = importlib.util.spec_from_file_location("cdm_ext_llm_provider_key_test", module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None

        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "sk-openai-compatible",
                "CDM_LLM_API_KEY": "sk-cdm-specific",
                "DEEPSEEK_API_KEY": "sk-deepseek",
            },
            clear=True,
        ):
            spec.loader.exec_module(module)

        self.assertEqual(module.get_llm_config()["api_key"], "sk-openai-compatible")


class ApiHardeningTests(unittest.TestCase):
    def test_safe_upload_name_strips_path_segments(self):
        from app.api.v1.tasks import _safe_upload_name

        self.assertEqual(_safe_upload_name("../evil.pdf"), "evil.pdf")
        self.assertEqual(_safe_upload_name(r"C:\tmp\report.pdf"), "report.pdf")
        self.assertEqual(_safe_upload_name(""), "upload.bin")

    def test_verify_api_key_rejects_invalid_key(self):
        from app.api import deps

        with patch.object(deps.settings, "API_KEY", "secret"):
            with self.assertRaises(HTTPException) as ctx:
                deps.verify_api_key("wrong")

        self.assertEqual(ctx.exception.status_code, 401)

    def test_verify_api_key_accepts_configured_key(self):
        from app.api import deps

        with patch.object(deps.settings, "API_KEY", "secret"):
            self.assertIsNone(deps.verify_api_key("secret"))


if __name__ == "__main__":
    unittest.main()
