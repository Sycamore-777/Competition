import asyncio
import random
from typing import Any

from app.pipeline.base import PipelineStep
from app.utils.logger import logger
from app.utils.mock_data import MOCK_PARSED_DOCUMENT


class DocumentParserStep(PipelineStep):
    step_name = "document_parsing"

    async def execute(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        delay = random.uniform(2.0, 3.0)
        logger.info("[{}] Document parsing started (mock delay={:.1f}s)", task_id, delay)
        await asyncio.sleep(delay)

        context["parsed_document"] = MOCK_PARSED_DOCUMENT
        logger.info("[{}] Document parsing completed", task_id)
        return context
