from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _merge_dict(a: dict[str, Any] | None, b: dict[str, Any] | None) -> dict[str, Any]:
    return {**(a or {}), **(b or {})}


class PipelineState(TypedDict, total=False):
    task_id: str

    parsed_document: dict[str, Any] | None
    extracted_fields: list[dict[str, Any]] | None
    action_recommendation: dict[str, Any] | None
    report: dict[str, Any] | None

    durations: Annotated[dict[str, float], _merge_dict]
    errors: Annotated[list[dict[str, Any]], operator.add]
