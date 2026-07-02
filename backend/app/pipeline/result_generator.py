import asyncio
import json
import random
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipeline.base import PipelineStep
from app.utils.logger import logger
from app.utils.mock_data import MOCK_EVIDENCE_MAP, MOCK_REPORT_SUMMARY


class ResultGeneratorStep(PipelineStep):
    step_name = "result_generation"

    async def execute(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        delay = random.uniform(0.5, 1.0)
        logger.info("[{}] Result generation started (mock delay={:.1f}s)", task_id, delay)
        await asyncio.sleep(delay)

        evidence_map = MOCK_EVIDENCE_MAP
        summary = MOCK_REPORT_SUMMARY
        summary["total_time_seconds"] = context.get("total_elapsed", 8.5)

        report = {
            "task_id": task_id,
            "extracted_fields": context.get("extracted_fields", []),
            "action_recommendation": context.get("action_recommendation", {}),
            "evidence_map": evidence_map,
            "summary": summary,
        }

        report_dir = settings.DATA_DIR / "report"
        report_dir.mkdir(parents=True, exist_ok=True)
        report_path = report_dir / f"{task_id}.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        context["evidence_map"] = evidence_map
        context["report_summary"] = summary
        context["report_path"] = str(report_path)
        logger.info("[{}] Result generation completed, report saved to {}", task_id, report_path)
        return context
