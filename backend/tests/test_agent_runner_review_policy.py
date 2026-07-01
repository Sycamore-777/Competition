import unittest


class AgentRunnerReviewPolicyTests(unittest.TestCase):
    def test_missing_fields_do_not_force_blocking_manual_review(self):
        from app.agent.runner import AgentRunner

        runner = AgentRunner(db=None)
        review = runner._manual_review_reason(
            {
                "extracted_fields": {
                    "fields": [],
                    "missing_fields": ["miss_distance_m", "collision_probability"],
                    "overall_confidence": 0.2,
                }
            }
        )

        self.assertIsNone(review)

    def test_explicit_manual_review_flag_is_still_respected(self):
        from app.agent.runner import AgentRunner

        runner = AgentRunner(db=None)
        review = runner._manual_review_reason(
            {
                "action_recommendation": {
                    "recommendation_type": "manual_review",
                    "confidence": 0.3,
                    "manual_review_required": True,
                    "manual_review_reason": "外部系统强制复核",
                }
            }
        )

        self.assertIsNotNone(review)
        self.assertEqual(review["reason"], "外部系统强制复核")


if __name__ == "__main__":
    unittest.main()
