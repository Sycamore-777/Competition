import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class ReportEncodingTests(unittest.TestCase):
    def test_build_report_writes_utf8_json(self):
        from app.agent.report_builder import build_report

        with patch.object(Path, "mkdir"), patch.object(Path, "write_text", autospec=True) as write_text:
            build_report(
                task_id="task-encoding",
                extracted_fields=[],
                action_recommendation={
                    "recommendation_type": "continue_observe",
                    "plugin_analysis_report": "relative area: 12 m²",
                },
                agent_trace={},
            )

        self.assertEqual(write_text.call_args.kwargs.get("encoding"), "utf-8")

    def test_runtime_stdout_is_reconfigured_to_utf8(self):
        logger_source = (ROOT / "backend" / "app" / "utils" / "logger.py").read_text(encoding="utf-8")
        external_source = (ROOT / "external" / "config_loader.py").read_text(encoding="utf-8")
        plugin_source = (ROOT / "external" / "collision_agent_with_physics.py").read_text(encoding="utf-8")

        self.assertIn('stream.reconfigure(encoding="utf-8", errors="replace")', logger_source)
        self.assertIn('stream.reconfigure(encoding="utf-8", errors="replace")', external_source)
        self.assertIn("ensure_utf8_stdio()", plugin_source)

    def test_report_markdown_uses_chinese_labels_and_useful_evidence(self):
        from app.agent.report_builder import build_report

        with patch.object(Path, "mkdir"), patch.object(Path, "write_text"):
            report = build_report(
                task_id="task-report-copy",
                extracted_fields=[
                    {
                        "name": "事件编号",
                        "value": "CDM-20260423-001",
                        "unit": "",
                        "evidence": {
                            "source": "cdm-app",
                            "page": 1,
                            "paragraph": 0,
                            "text": "message_id",
                        },
                    }
                ],
                action_recommendation={
                    "recommendation_type": "immediate_evade",
                    "confidence": 0.92,
                    "reasoning": "建议立即执行规避机动。",
                    "matched_rules": [],
                },
                agent_trace={},
            )

        markdown = report["report_markdown"]
        self.assertIn("### 二、关键信息", markdown)
        self.assertNotIn("### 二、关键字段", markdown)
        self.assertIn("- 建议类型: 立即规避", markdown)
        self.assertIn("来源 cdm-app", markdown)
        self.assertIn("依据: message_id = CDM-20260423-001", markdown)

    def test_report_markdown_surfaces_physics_conflict_as_main_conclusion(self):
        from app.agent.report_builder import build_report

        with patch.object(Path, "mkdir"), patch.object(Path, "write_text"):
            report = build_report(
                task_id="task-physics-conflict",
                extracted_fields=[],
                action_recommendation={
                    "recommendation_type": "data_conflict_review",
                    "confidence": 0.6,
                    "reasoning": "物理校验与外部 CDM 差异显著，建议复核。",
                    "matched_rules": [],
                    "plugin_physics_check": {
                        "status": "conflict",
                        "message": "用户 TLE SGP4 与外部 CDM 差异显著。",
                        "distance_delta_m": 4244274.71,
                        "tca_delta_seconds": 600,
                    },
                    "plugin_analysis_report": "最终建议: 人工复核",
                },
                agent_trace={},
            )

        self.assertEqual(report["summary"]["conclusion"], "数据冲突")
        markdown = report["report_markdown"]
        self.assertIn("- 建议类型: 数据冲突", markdown)
        self.assertIn("### 物理校验", markdown)
        self.assertIn("用户 TLE SGP4 与外部 CDM 差异显著", markdown)
        self.assertNotIn("最终建议: 人工复核", markdown)
        self.assertNotIn("```text", markdown)


if __name__ == "__main__":
    unittest.main()
