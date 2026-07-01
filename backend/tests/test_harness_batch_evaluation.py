import unittest


class HarnessBatchEvaluationTests(unittest.TestCase):
    def test_batch_evaluator_aggregates_pass_conflict_and_missing_data(self):
        from app.agent.harness_evaluator import evaluate_harness_reports

        reports = [
            {
                "summary": {"overall_status": "passed", "executed_checks": 2, "total_checks": 2},
                "runs": [
                    {"check_id": "cdm_schema", "status": "passed"},
                    {"check_id": "sgp4_physics", "status": "consistent"},
                ],
            },
            {
                "summary": {"overall_status": "conflict", "executed_checks": 2, "total_checks": 2},
                "runs": [
                    {"check_id": "cdm_schema", "status": "passed"},
                    {"check_id": "sgp4_physics", "status": "conflict"},
                ],
            },
            {
                "summary": {"overall_status": "partial", "executed_checks": 1, "total_checks": 2},
                "runs": [
                    {"check_id": "cdm_schema", "status": "warning"},
                    {"check_id": "sgp4_physics", "status": "skipped"},
                ],
            },
        ]

        evaluation = evaluate_harness_reports(reports)

        self.assertEqual(evaluation["total_cases"], 3)
        self.assertEqual(evaluation["status_counts"]["passed"], 1)
        self.assertEqual(evaluation["status_counts"]["conflict"], 1)
        self.assertEqual(evaluation["status_counts"]["partial"], 1)
        self.assertEqual(evaluation["check_execution_rate"], 5 / 6)
        self.assertEqual(evaluation["conflict_rate"], 1 / 3)
        self.assertEqual(evaluation["missing_data_rate"], 1 / 3)
        self.assertEqual(evaluation["case_results"][2]["missing_checks"], ["sgp4_physics"])

    def test_batch_evaluator_formats_markdown_for_competition_evidence(self):
        from app.agent.harness_evaluator import evaluate_harness_reports, format_harness_evaluation_markdown

        evaluation = evaluate_harness_reports(
            [
                {
                    "summary": {"overall_status": "partial", "executed_checks": 1, "total_checks": 2},
                    "runs": [
                        {"check_id": "cdm_schema", "status": "passed"},
                        {"check_id": "sgp4_physics", "status": "skipped"},
                    ],
                }
            ]
        )

        markdown = format_harness_evaluation_markdown(evaluation)

        self.assertIn("Harness 批量评测", markdown)
        self.assertIn("总样例数: 1", markdown)
        self.assertIn("校验执行率: 50.0%", markdown)
        self.assertIn("缺失数据率: 100.0%", markdown)


if __name__ == "__main__":
    unittest.main()
