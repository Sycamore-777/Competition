import asyncio
import random
from typing import Any

from app.pipeline.base import PipelineStep
from app.utils.logger import logger
from app.utils.mock_data import MOCK_ACTION_RECOMMENDATION


class ActionAdvisorStep(PipelineStep):
    step_name = "action_advisory"

    async def execute(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        delay = random.uniform(2.0, 3.0)
        logger.info("[{}] Action advisory started (mock delay={:.1f}s)", task_id, delay)
        await asyncio.sleep(delay)

        context["action_recommendation"] = MOCK_ACTION_RECOMMENDATION
        logger.info(
            "[{}] Action advisory completed, recommendation: {}",
            task_id,
            MOCK_ACTION_RECOMMENDATION["recommendation_type"],
        )
        return context
