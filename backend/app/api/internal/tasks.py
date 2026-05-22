from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agent.schemas import (
    AgentPlanPayload,
    ArtifactPayload,
    FailPayload,
    FinalizePayload,
    ManualReviewPayload,
    StepStatusPayload,
    ToolCallPayload,
)
from app.database import get_db
from app.models.task import AgentPlan, AgentToolCall, ManualReviewRecord, Task, TaskArtifact
from app.schemas.common import APIResponse, StepName, TaskStatus

router = APIRouter()


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _get_task_or_404(db: Session, task_id: str) -> Task:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


def _ensure_step_statuses(task: Task) -> dict[str, Any]:
    statuses = _json_loads(task.step_statuses, {})
    for step in StepName:
        statuses.setdefault(step.value, {"status": "wait"})
    return statuses


@router.get("/tasks/{task_id}/context", response_model=APIResponse)
async def get_task_context(task_id: str, db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    return APIResponse(
        data={
            "task_id": task.id,
            "task_type": task.task_type,
            "input_files": _json_loads(task.input_files, []),
            "input_url": task.input_url,
            "strategy_config": _json_loads(task.strategy_config, {}),
            "current_status": task.status,
            "retry_count": task.retry_count,
        }
    )


@router.post("/tasks/{task_id}/plan", response_model=APIResponse)
async def save_plan(task_id: str, payload: AgentPlanPayload, db: Session = Depends(get_db)):
    _get_task_or_404(db, task_id)
    existing = db.query(AgentPlan).filter(AgentPlan.id == payload.plan_id).first()
    if existing:
        plan = existing
    else:
        plan = AgentPlan(id=payload.plan_id, task_id=task_id)
        db.add(plan)

    plan.model = payload.model
    plan.goal = payload.goal
    plan.steps_json = _json_dumps([step.model_dump() for step in payload.steps])
    plan.raw_plan_json = _json_dumps(payload.raw_plan)
    if payload.created_at:
        plan.created_at = payload.created_at.replace(tzinfo=None)
    db.commit()
    return APIResponse(data={"plan_id": payload.plan_id})


@router.post("/tasks/{task_id}/steps/{step_name}", response_model=APIResponse)
async def update_step(
    task_id: str,
    step_name: str,
    payload: StepStatusPayload,
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    statuses = _ensure_step_statuses(task)
    statuses[step_name] = payload.model_dump()
    task.step_statuses = _json_dumps(statuses)
    task.current_step = step_name if payload.status == "running" else task.current_step
    if payload.status in {"completed", "failed", "skipped"} and task.current_step == step_name:
        task.current_step = None
    if payload.status == "running":
        task.status = TaskStatus.RUNNING
    db.commit()
    return APIResponse(data={"step": step_name, "status": payload.status})


@router.post("/tasks/{task_id}/tool-calls", response_model=APIResponse)
async def record_tool_call(
    task_id: str,
    payload: ToolCallPayload,
    db: Session = Depends(get_db),
):
    _get_task_or_404(db, task_id)
    call = db.query(AgentToolCall).filter(AgentToolCall.id == payload.tool_call_id).first()
    if not call:
        call = AgentToolCall(
            id=payload.tool_call_id,
            task_id=task_id,
            plan_id=payload.plan_id,
            tool_name=payload.tool_name,
            step_name=payload.step_name,
        )
        db.add(call)
    call.input_summary_json = _json_dumps(payload.input_summary)
    call.output_summary_json = _json_dumps(payload.output_summary)
    call.status = payload.status
    call.duration = payload.duration
    call.error = payload.error
    if payload.status in {"completed", "failed"}:
        call.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return APIResponse(data={"tool_call_id": payload.tool_call_id})


@router.post("/tasks/{task_id}/manual-review", response_model=APIResponse)
async def mark_manual_review(
    task_id: str,
    payload: ManualReviewPayload,
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    record = ManualReviewRecord(
        task_id=task_id,
        reason=payload.reason,
        detail_json=_json_dumps(
            {**payload.detail, "suggested_action": payload.suggested_action}
        ),
    )
    db.add(record)
    statuses = _ensure_step_statuses(task)
    statuses[StepName.MANUAL_REVIEW.value] = {
        "status": "running",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": None,
        "duration": None,
        "error": None,
        "metadata": {"reason": payload.reason, "detail": payload.detail},
    }
    task.status = TaskStatus.MANUAL_REVIEW
    task.current_step = StepName.MANUAL_REVIEW.value
    task.step_statuses = _json_dumps(statuses)
    task.error_message = payload.reason
    db.commit()
    return APIResponse(data={"manual_review_id": record.id})


@router.post("/tasks/{task_id}/artifacts", response_model=APIResponse)
async def save_artifact(
    task_id: str,
    payload: ArtifactPayload,
    db: Session = Depends(get_db),
):
    _get_task_or_404(db, task_id)
    artifact = TaskArtifact(
        task_id=task_id,
        artifact_type=payload.artifact_type,
        name=payload.name,
        ref=payload.ref,
        storage_path=payload.storage_path,
        summary_json=_json_dumps(payload.summary),
    )
    db.add(artifact)
    db.commit()
    return APIResponse(data={"artifact_id": artifact.id, "ref": artifact.ref})


@router.post("/tasks/{task_id}/finalize", response_model=APIResponse)
async def finalize_task(
    task_id: str,
    payload: FinalizePayload,
    db: Session = Depends(get_db),
):
    task = _get_task_or_404(db, task_id)
    statuses = _ensure_step_statuses(task)
    statuses[StepName.FINALIZATION.value] = {
        "status": "completed",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "duration": 0,
        "error": None,
        "metadata": payload.agent_trace_summary,
    }
    result = {
        **payload.result,
        "agent_trace_summary": payload.agent_trace_summary,
    }
    task.status = TaskStatus.COMPLETED
    task.current_step = None
    task.step_statuses = _json_dumps(statuses)
    task.result = _json_dumps(result)
    task.error_message = None
    db.commit()
    return APIResponse(data={"task_id": task_id, "status": TaskStatus.COMPLETED})


@router.post("/tasks/{task_id}/fail", response_model=APIResponse)
async def fail_task(task_id: str, payload: FailPayload, db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    statuses = _ensure_step_statuses(task)
    if payload.step:
        statuses[payload.step] = {
            "status": "failed",
            "started_at": None,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "duration": None,
            "error": payload.error,
            "metadata": payload.detail,
        }
    task.status = TaskStatus.FAILED
    task.current_step = None
    task.step_statuses = _json_dumps(statuses)
    task.error_message = payload.error
    db.commit()
    return APIResponse(data={"task_id": task_id, "status": TaskStatus.FAILED})


@router.get("/tasks/{task_id}/agent-state", response_model=APIResponse)
async def get_agent_state(task_id: str, db: Session = Depends(get_db)):
    task = _get_task_or_404(db, task_id)
    plan = (
        db.query(AgentPlan)
        .filter(AgentPlan.task_id == task_id)
        .order_by(AgentPlan.created_at.desc())
        .first()
    )
    tool_calls = (
        db.query(AgentToolCall)
        .filter(AgentToolCall.task_id == task_id)
        .order_by(AgentToolCall.created_at.asc())
        .all()
    )
    artifacts = (
        db.query(TaskArtifact)
        .filter(TaskArtifact.task_id == task_id)
        .order_by(TaskArtifact.created_at.asc())
        .all()
    )
    manual_review = (
        db.query(ManualReviewRecord)
        .filter(ManualReviewRecord.task_id == task_id)
        .order_by(ManualReviewRecord.created_at.desc())
        .first()
    )
    return APIResponse(
        data={
            "task_id": task_id,
            "status": task.status,
            "plan": None
            if not plan
            else {
                "plan_id": plan.id,
                "model": plan.model,
                "goal": plan.goal,
                "steps": _json_loads(plan.steps_json, []),
                "raw_plan": _json_loads(plan.raw_plan_json, {}),
                "created_at": plan.created_at.isoformat(),
            },
            "steps": _json_loads(task.step_statuses, {}),
            "tool_calls": [
                {
                    "tool_call_id": call.id,
                    "plan_id": call.plan_id,
                    "tool_name": call.tool_name,
                    "step_name": call.step_name,
                    "input_summary": _json_loads(call.input_summary_json, {}),
                    "output_summary": _json_loads(call.output_summary_json, {}),
                    "status": call.status,
                    "duration": call.duration,
                    "error": call.error,
                    "created_at": call.created_at.isoformat(),
                    "finished_at": call.finished_at.isoformat() if call.finished_at else None,
                }
                for call in tool_calls
            ],
            "artifacts": [
                {
                    "artifact_id": artifact.id,
                    "artifact_type": artifact.artifact_type,
                    "name": artifact.name,
                    "ref": artifact.ref,
                    "storage_path": artifact.storage_path,
                    "summary": _json_loads(artifact.summary_json, {}),
                    "created_at": artifact.created_at.isoformat(),
                }
                for artifact in artifacts
            ],
            "errors": [task.error_message] if task.error_message else [],
            "manual_review": None
            if not manual_review
            else {
                "manual_review_id": manual_review.id,
                "reason": manual_review.reason,
                "detail": _json_loads(manual_review.detail_json, {}),
                "status": manual_review.status,
                "created_at": manual_review.created_at.isoformat(),
            },
        }
    )
