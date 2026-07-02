from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.agent.evaluation_harness import load_default_evaluation_harness
from app.agent.skill_pack import load_collision_warning_skill_pack


router = APIRouter()


class EvaluationScoreRequest(BaseModel):
    case_id: str
    report: dict[str, Any]


@router.get("/evaluation/harness")
async def get_evaluation_harness() -> dict[str, Any]:
    harness = load_default_evaluation_harness()
    skill_pack = load_collision_warning_skill_pack()
    return {
        "skill_pack": skill_pack.summary(),
        "score_weights": harness.score_weights,
        "cases": [
            {
                "case_id": case.case_id,
                "title": case.title,
                "input_mode": case.input_mode,
                "required_fields": case.required_fields,
                "expected_recommendation": case.expected_recommendation,
                "require_mineru": case.require_mineru,
                "expected_harness_checks": case.expected_harness_checks,
                "expected_rules": case.expected_rules,
            }
            for case in harness.cases
        ],
    }


@router.post("/evaluation/score")
async def score_evaluation_report(payload: EvaluationScoreRequest) -> dict[str, Any]:
    harness = load_default_evaluation_harness()
    case = next((item for item in harness.cases if item.case_id == payload.case_id), None)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Evaluation case not found: {payload.case_id}")
    scorecard = harness.evaluate_reports([(case, payload.report)])
    scorecard["markdown"] = harness.format_markdown(scorecard)
    return scorecard
