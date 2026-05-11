import asyncio
import random
from typing import Any

from app.pipeline.base import PipelineStep
from app.utils.logger import logger
from app.utils.mock_data import MOCK_EXTRACTED_FIELDS


class FieldExtractorStep(PipelineStep):
    step_name = "field_extraction"

    async def execute(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        delay = random.uniform(1.0, 2.0)
        logger.info("[{}] Field extraction started (mock delay={:.1f}s)", task_id, delay)
        await asyncio.sleep(delay)

        context["extracted_fields"] = MOCK_EXTRACTED_FIELDS
        logger.info("[{}] Field extraction completed, {} fields extracted", task_id, len(MOCK_EXTRACTED_FIELDS))
        return context
