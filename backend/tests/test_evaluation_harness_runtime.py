import unittest


class EvaluationHarnessRuntimeTests(unittest.TestCase):
    def test_default_harness_loads_cases_and_competition_dimensions(self):
        from app.agent.evaluation_harness import load_default_evaluation_harness

        harness = load_default_evaluation_harness()

        self.assertGreaterEqual(len(harness.cases), 2)
        self.assertEqual(harness.score_weights["复杂文档解析与结构化输出"], 20)
        self.assertEqual(harness.score_weights["MinerU 工具调用与异常恢复"], 15)
        self.assertTrue(any(case.input_mode == "pdf" for case in harness.cases))
        self.assertTrue(any(case.input_mode == "text" for case in harness.cases))

    def test_evaluation_harness_scores_report_and_formats_markdown(self):
        from app.agent.evaluation_harness import EvaluationCase, load_default_evaluation_harness

        harness = load_default_evaluation_harness()
        case = EvaluationCase(
            case_id="pdf-high-risk-demo",
            title="高风险 PDF CDM",
            input_mode="pdf",
            required_fields=[
                "目标标识",
                "碰撞对象",
                "最近接近时间",
                "最小距离",
                "碰撞概率",
            ],
            expected_recommendation="orbit_maintain",
            require_mineru=True,
            expected_harness_checks=["cdm_schema", "sgp4_physics"],
            expected_rules=["R-002", "R-004"],
        )
        report = {
            "extracted_fields": [
                {"name": "目标标识", "value": "SAT-A", "unit": "", "evidence": {"source": "case.pdf", "page": 1}},
                {"name": "碰撞对象", "value": "DEBRIS-B", "unit": "", "evidence": {"source": "case.pdf", "page": 1}},
                {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": "", "evidence": {"source": "case.pdf", "page": 1}},
                {"name": "最小距离", "value": 842.5, "unit": "m", "evidence": {"source": "case.pdf", "page": 2}},
                {"name": "碰撞概率", "value": 0.0002, "unit": "", "evidence": {"source": "case.pdf", "page": 2}},
            ],
            "action_recommendation": {
                "recommendation_type": "orbit_maintain",
                "matched_rules": [{"rule_id": "R-002"}, {"rule_id": "R-004"}],
                "mineru_quality": {
                    "fallback_level": "mineru_api",
                    "quality_grade": "A",
                    "field_coverage": 1.0,
                    "evidence_coverage": 1.0,
                },
                "validation_harness": {
                    "summary": {"overall_status": "passed", "executed_checks": 2, "total_checks": 2},
                    "runs": [
                        {"check_id": "cdm_schema", "status": "passed"},
                        {"check_id": "sgp4_physics", "status": "consistent"},
                    ],
                },
                "skill_pack": {"pack_id": "collision-warning-cdm"},
            },
            "agent_trace_summary": {"tool_call_count": 4},
            "report_markdown": "## 简报\n\n### Skill / Harness 校验摘要\n\n### MinerU 解析质量",
        }

        result = harness.evaluate_report(case, report)
        scorecard = harness.evaluate_reports([(case, report)])
        markdown = harness.format_markdown(scorecard)

        self.assertGreaterEqual(result.total_score, 90)
        self.assertEqual(scorecard["total_cases"], 1)
        self.assertGreaterEqual(scorecard["average_score"], 90)
        self.assertIn("复杂文档解析与结构化输出", scorecard["dimension_averages"])
        self.assertIn("Evaluation Harness 评测报告", markdown)
        self.assertIn("高风险 PDF CDM", markdown)


if __name__ == "__main__":
    unittest.main()
