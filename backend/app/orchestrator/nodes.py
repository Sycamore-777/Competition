from __future__ import annotations

import time
from typing import Any

from app.orchestrator.client import call_internal
from app.orchestrator.state import PipelineState
from app.schemas.common import StepName


async def parse_node(state: PipelineState) -> dict[str, Any]:
    step = StepName.DOCUMENT_PARSING.value
    started = time.time()

    # TODO: align to upstream schema when real agent exposes request contract.
    head = await call_internal("POST", "/internal/parser/parse", step, json={"task_id": state["task_id"]})
    doc_id = head["doc_id"]
    full = await call_internal("GET", f"/internal/parser/{doc_id}", step)

    return {
        "parsed_document": full,
        "durations": {step: round(time.time() - started, 3)},
    }


async def extract_node(state: PipelineState) -> dict[str, Any]:
    step = StepName.FIELD_EXTRACTION.value
    started = time.time()

    data = await call_internal(
        "POST",
        "/internal/extractor/event",
        step,
        json={"task_id": state["task_id"], "doc_id": (state.get("parsed_document") or {}).get("doc_id")},
    )

    return {
        "extracted_fields": data,
        "durations": {step: round(time.time() - started, 3)},
    }


async def advise_node(state: PipelineState) -> dict[str, Any]:
    step = StepName.ACTION_ADVISORY.value
    started = time.time()

    data = await call_internal(
        "POST",
        "/internal/validator/action",
        step,
        json={"task_id": state["task_id"], "fields": state.get("extracted_fields") or []},
    )

    return {
        "action_recommendation": data,
        "durations": {step: round(time.time() - started, 3)},
    }


async def generate_node(state: PipelineState) -> dict[str, Any]:
    step = StepName.RESULT_GENERATION.value
    started = time.time()

    data = await call_internal(
        "POST",
        "/internal/report/generate",
        step,
        json={
            "task_id": state["task_id"],
            "fields": state.get("extracted_fields") or [],
            "recommendation": state.get("action_recommendation") or {},
        },
    )

    return {
        "report": data,
        "durations": {step: round(time.time() - started, 3)},
    }
