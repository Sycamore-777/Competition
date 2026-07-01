import unittest
from pathlib import Path
from unittest.mock import patch


class MinerUQualityProfileTests(unittest.IsolatedAsyncioTestCase):
    def test_quality_profile_scores_required_fields_and_evidence_coverage(self):
        from app.agent.domain_skill import load_collision_warning_skill
        from app.agent.mineru_quality import build_mineru_quality_profile

        skill = load_collision_warning_skill()
        cdm_clean = {
            "message_id": "CDM-20260614-042",
            "primary_object_name": "EARTH-OBS-7",
            "secondary_object_name": "CZ-2D DEB",
            "tca_utc": "2026-06-14T09:32:10Z",
            "miss_distance_m": 482.0,
            "collision_probability": 0.0017,
        }
        fields = [
            {"name": "目标标识", "value": "EARTH-OBS-7", "evidence": {"source": "warning.pdf", "page": 2}},
            {"name": "碰撞对象", "value": "CZ-2D DEB", "evidence": {"source": "warning.pdf", "page": 2}},
            {"name": "最近接近时间", "value": "2026-06-14T09:32:10Z", "evidence": {"source": "warning.pdf", "page": 3}},
            {"name": "最小距离", "value": 482.0, "evidence": {"source": "warning.pdf", "page": 3}},
            {"name": "碰撞概率", "value": 0.0017, "evidence": {"source": "warning.pdf", "page": 3}},
        ]

        profile = build_mineru_quality_profile(
            parse_summary={
                "source": "cdm-app",
                "parse_status": "completed",
                "extractor_source": "MinerU API",
                "pages": 4,
            },
            cdm_clean=cdm_clean,
            fields=fields,
            skill=skill,
        )

        self.assertEqual(profile["quality_grade"], "A")
        self.assertEqual(profile["required_fields_found"], 5)
        self.assertEqual(profile["required_fields_total"], 5)
        self.assertEqual(profile["field_coverage"], 1.0)
        self.assertEqual(profile["evidence_coverage"], 1.0)
        self.assertIn("MinerU API", profile["pipeline_attempts"][0]["stage"])
        self.assertIn("字段覆盖 100%", profile["recovery_summary"])

    async def test_parse_document_attaches_quality_profile_for_cdm_app_result(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def parse_cdm_pdf(self, file_path: str):
                return {
                    "cdm_app_task_id": "cdm-task-1",
                    "parse_status": "recovered",
                    "extractor_source": "magic-pdf ocr",
                    "warnings": ["MinerU API timeout, downgraded to OCR"],
                    "cdm_clean": {
                        "message_id": "CDM-20260614-042",
                        "primary_object_name": "EARTH-OBS-7",
                        "secondary_object_name": "CZ-2D DEB",
                        "tca_utc": "2026-06-14T09:32:10Z",
                        "miss_distance_m": 482.0,
                    },
                }

        tools = AgentTools(db=None, client=FakeClient())
        parsed = await tools.parse_document(
            "task-mineru-quality",
            {
                "task_context": {
                    "input_files": [
                        {
                            "original_name": "warning.pdf",
                            "stored_path": r"D:\data\warning.pdf",
                            "file_type": ".pdf",
                        }
                    ]
                }
            },
        )

        quality = parsed["mineru_quality"]
        self.assertEqual(quality["fallback_level"], "magic_pdf_ocr")
        self.assertEqual(quality["required_fields_found"], 4)
        self.assertEqual(quality["quality_grade"], "B")
        self.assertIn("降级", quality["recovery_summary"])

    def test_report_markdown_surfaces_mineru_quality_and_evidence_chain(self):
        from app.agent.report_builder import build_report

        fields = [
            {
                "name": "碰撞概率",
                "value": 0.0017,
                "unit": "",
                "confidence": 0.93,
                "evidence": {
                    "source": "realistic_cdm_high_risk.pdf",
                    "page": 3,
                    "paragraph": 4,
                    "text": "COLLISION_PROBABILITY : 1.70E-03",
                },
            }
        ]
        with patch.object(Path, "mkdir"), patch.object(Path, "write_text"):
            report = build_report(
                task_id="task-quality-report",
                extracted_fields=fields,
                action_recommendation={
                    "recommendation_type": "immediate_evade",
                    "confidence": 0.9,
                    "reasoning": "高风险。",
                    "matched_rules": [
                        {
                            "rule_id": "R-001",
                            "rule_name": "高概率阈值规则",
                            "condition": "Pc >= high_probability",
                            "threshold": "1.00e-03",
                            "actual": "1.70e-03",
                        }
                    ],
                    "mineru_quality": {
                        "quality_grade": "A",
                        "field_coverage": 1.0,
                        "evidence_coverage": 1.0,
                        "recovery_summary": "MinerU API 完成解析，字段覆盖 100%。",
                    },
                    "validation_harness": {
                        "summary": {"overall_status": "partial"},
                        "runs": [{"check_id": "sgp4_physics", "name": "SGP4 物理一致性校验", "status": "skipped", "message": "缺少 TLE"}],
                    },
                },
                agent_trace={},
            )

        markdown = report["report_markdown"]
        self.assertIn("### MinerU 解析质量", markdown)
        self.assertIn("质量等级: A", markdown)
        self.assertIn("### 字段证据链", markdown)
        self.assertIn("碰撞概率 -> 高概率阈值规则 -> SGP4 物理一致性校验", markdown)


if __name__ == "__main__":
    unittest.main()
