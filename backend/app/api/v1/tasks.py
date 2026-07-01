import json
from pathlib import Path
from typing import Any
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.task import AgentPlan, AgentToolCall, ManualReviewRecord, TaskArtifact
from app.schemas.common import APIResponse, TaskStatus
from app.schemas.task import (
    TaskCreateResponse,
    TaskRetryResponse,
    TaskResultResponse,
    TaskStatusResponse,
)
from app.agent.runner import start_agent_task
from app.agent.report_builder import build_report
from app.agent.tools import _cdm_clean_to_fields
from app.services.pipeline_service import run_pipeline
from app.services.task_service import (
    create_task,
    get_all_tasks,
    get_task,
    reset_task_for_retry,
)
from app.utils.logger import logger

router = APIRouter()


def _safe_upload_name(filename: str | None) -> str:
    if not filename:
        return "upload.bin"
    safe_name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return safe_name or "upload.bin"


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _build_status_response(task: Any) -> TaskStatusResponse:
    step_statuses_raw = json.loads(task.step_statuses) if task.step_statuses else {}
    strategy_config = json.loads(task.strategy_config) if task.strategy_config else None
    input_files = json.loads(task.input_files) if task.input_files else []
    return TaskStatusResponse(
        task_id=task.id,
        task_type=task.task_type,
        status=task.status,
        current_step=task.current_step,
        step_statuses=step_statuses_raw,
        input_files=input_files,
        input_url=task.input_url,
        strategy_config=strategy_config,
        retry_count=task.retry_count,
        error_message=task.error_message,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.post("/tasks", response_model=APIResponse[TaskCreateResponse])
async def create_task_endpoint(
    background_tasks: BackgroundTasks,
    task_type: str = Form(...),
    url: str | None = Form(None),
    text_input: str | None = Form(None),
    strategy_config: str | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    input_files_meta: list[dict[str, Any]] = []
    raw_dir = settings.DATA_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    file_contents: list[bytes] = []
    for f in files:
        content = await f.read()
        file_contents.append(content)
        file_meta = {
            "original_name": _safe_upload_name(f.filename),
            "stored_path": "",
            "file_type": Path(_safe_upload_name(f.filename)).suffix.lower() if f.filename else "",
            "size": len(content),
        }
        input_files_meta.append(file_meta)

    if text_input and text_input.strip():
        content = text_input.strip().encode("utf-8")
        file_contents.append(content)
        input_files_meta.append(
            {
                "original_name": "chat-input.txt",
                "stored_path": "",
                "file_type": ".txt",
                "size": len(content),
            }
        )

    strategy = None
    if strategy_config:
        try:
            strategy = json.loads(strategy_config)
        except json.JSONDecodeError:
            strategy = {"auto_retry": True, "max_retries": 3, "timeout": 600, "precision": "standard"}
    else:
        strategy = {"auto_retry": True, "max_retries": 3, "timeout": 600, "precision": "standard"}

    task = create_task(
        db=db,
        task_type=task_type,
        input_files=input_files_meta,
        input_url=url,
        strategy_config=strategy,
    )

    task_dir = raw_dir / task.id
    task_dir.mkdir(parents=True, exist_ok=True)
    for i, content in enumerate(file_contents):
        fname = _safe_upload_name(input_files_meta[i]["original_name"])
        if fname:
            dest = task_dir / fname
            dest.write_bytes(content)
            input_files_meta[i]["stored_path"] = str(dest)
    task.input_files = json.dumps(input_files_meta)
    db.commit()

    if settings.ORCHESTRATION_MODE == "agent":
        start_agent_task(task.id)
    else:
        background_tasks.add_task(run_pipeline, task.id)
    logger.info("Task created: {}, type: {}", task.id, task_type)

    return APIResponse(
        data=TaskCreateResponse(
            task_id=task.id,
            status=TaskStatus.PENDING,
            created_at=task.created_at,
        )
    )


@router.get("/tasks", response_model=APIResponse[list[TaskStatusResponse]])
async def list_tasks(db: Session = Depends(get_db)):
    tasks = get_all_tasks(db)
    return APIResponse(data=[_build_status_response(t) for t in tasks])


@router.get("/tasks/{task_id}", response_model=APIResponse[TaskStatusResponse])
async def get_task_status(task_id: str, db: Session = Depends(get_db)):
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return APIResponse(data=_build_status_response(task))


@router.get("/tasks/{task_id}/result", response_model=APIResponse[TaskResultResponse])
async def get_task_result(task_id: str, db: Session = Depends(get_db)):
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(status_code=400, detail=f"Task status is {task.status}, not completed")

    result = json.loads(task.result) if task.result else {}
    return APIResponse(
        data=TaskResultResponse(
            task_id=task.id,
            extracted_fields=result.get("extracted_fields", []),
            action_recommendation=result.get("action_recommendation", {}),
            evidence_map=result.get("evidence_map", []),
            report_path=result.get("report_path"),
            summary=result.get("summary", result.get("report_summary", {})),
            report_markdown=result.get("report_markdown"),
            agent_trace_summary=result.get("agent_trace_summary"),
        )
    )


@router.post("/tasks/{task_id}/manual-review/approve", response_model=APIResponse[TaskResultResponse])
async def approve_manual_review(task_id: str, db: Session = Depends(get_db)):
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != TaskStatus.MANUAL_REVIEW:
        raise HTTPException(status_code=400, detail=f"Task status is {task.status}, not manual_review")

    artifacts = (
        db.query(TaskArtifact)
        .filter(TaskArtifact.task_id == task_id)
        .order_by(TaskArtifact.created_at.asc())
        .all()
    )
    artifact_by_type = {artifact.artifact_type: artifact for artifact in artifacts}
    parsed_summary = _json_loads(
        artifact_by_type.get("parsed_document").summary_json if artifact_by_type.get("parsed_document") else None,
        {},
    )
    action_summary = _json_loads(
        artifact_by_type.get("action_recommendation").summary_json if artifact_by_type.get("action_recommendation") else None,
        {},
    )

    review = (
        db.query(ManualReviewRecord)
        .filter(ManualReviewRecord.task_id == task_id)
        .order_by(ManualReviewRecord.created_at.desc())
        .first()
    )
    review_detail = _json_loads(review.detail_json if review else None, {})
    cdm_clean = review_detail.get("cdm_clean") or parsed_summary.get("cdm_clean") or {}
    extracted_fields = _cdm_clean_to_fields(cdm_clean) if cdm_clean else []
    recommendation = {
        "recommendation_type": review_detail.get("recommendation_type")
        or action_summary.get("recommendation_type")
        or "manual_review",
        "confidence": review_detail.get("confidence") or action_summary.get("confidence") or 0,
        "reasoning": (
            "人工复核已确认 CDM 校验差异可接受，继续生成报告。"
            if review_detail
            else "人工复核已确认，继续生成报告。"
        ),
        "matched_rules": [],
        "multi_agent_eval": None,
        "manual_review_required": False,
        "manual_review_resolution": "approved",
        "cdm_validation": review_detail.get("cdm_validation"),
    }
    plan = (
        db.query(AgentPlan)
        .filter(AgentPlan.task_id == task_id)
        .order_by(AgentPlan.created_at.desc())
        .first()
    )
    tool_call_ids = [
        call.id
        for call in db.query(AgentToolCall)
        .filter(AgentToolCall.task_id == task_id)
        .order_by(AgentToolCall.created_at.asc())
        .all()
    ]
    approved_at = datetime.now(timezone.utc)
    task_created_at = task.created_at
    if task_created_at.tzinfo is None:
        task_created_at = task_created_at.replace(tzinfo=timezone.utc)
    total_time_seconds = max(0, (approved_at - task_created_at).total_seconds())

    report = build_report(
        task_id=task_id,
        extracted_fields=extracted_fields,
        action_recommendation=recommendation,
        agent_trace={"plan_id": plan.id if plan else None, "tool_call_ids": tool_call_ids},
        total_time_seconds=total_time_seconds,
    )
    report["agent_trace_summary"] = {
        **(report.get("agent_trace_summary") or {}),
        "manual_review": True,
        "manual_review_resolution": "approved",
    }
    if report.get("report_path"):
        Path(report["report_path"]).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    statuses = _json_loads(task.step_statuses, {})
    now = approved_at.isoformat()
    statuses["manual_review"] = {
        "status": "completed",
        "started_at": statuses.get("manual_review", {}).get("started_at"),
        "finished_at": now,
        "duration": 0,
        "error": None,
        "metadata": {"manual_review_resolution": "approved"},
    }
    statuses["report_generation"] = {
        "status": "completed",
        "started_at": now,
        "finished_at": now,
        "duration": 0,
        "error": None,
        "metadata": {"source": "manual_review_approve"},
    }
    statuses["result_generation"] = {
        "status": "completed",
        "started_at": now,
        "finished_at": now,
        "duration": 0,
        "error": None,
        "metadata": {"source": "manual_review_approve"},
    }
    statuses["finalization"] = {
        "status": "completed",
        "started_at": now,
        "finished_at": now,
        "duration": 0,
        "error": None,
        "metadata": {"manual_review_resolution": "approved"},
    }
    task.status = TaskStatus.COMPLETED
    task.current_step = None
    task.error_message = None
    task.step_statuses = json.dumps(statuses, ensure_ascii=False)
    task.result = json.dumps(report, ensure_ascii=False)

    if review:
        review.status = "approved"
        review.resolution_json = json.dumps(
            {"action": "generate_report", "report_path": report.get("report_path")},
            ensure_ascii=False,
        )
        review.resolved_at = approved_at.replace(tzinfo=None)

    db.add(
        TaskArtifact(
            task_id=task_id,
            artifact_type="report",
            name="Report",
            ref=report.get("report_path"),
            storage_path=report.get("report_path"),
            summary_json=json.dumps(report.get("summary") or {}, ensure_ascii=False),
        )
    )
    db.commit()

    return APIResponse(
        data=TaskResultResponse(
            task_id=task.id,
            extracted_fields=report.get("extracted_fields", []),
            action_recommendation=report.get("action_recommendation", {}),
            evidence_map=report.get("evidence_map", []),
            report_path=report.get("report_path"),
            summary=report.get("summary", {}),
            report_markdown=report.get("report_markdown"),
            agent_trace_summary=report.get("agent_trace_summary"),
        )
    )


@router.post("/tasks/{task_id}/retry", response_model=APIResponse[TaskRetryResponse])
async def retry_task(
    task_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    task = get_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in (TaskStatus.FAILED, TaskStatus.MANUAL_REVIEW):
        raise HTTPException(status_code=400, detail=f"Cannot retry task with status {task.status}")

    task = reset_task_for_retry(db, task_id)
    if settings.ORCHESTRATION_MODE == "agent":
        start_agent_task(task_id)
    else:
        background_tasks.add_task(run_pipeline, task_id)
    logger.info("Task retried: {}", task_id)

    return APIResponse(
        data=TaskRetryResponse(
            task_id=task_id,
            status=TaskStatus.PENDING,
            retry_count=task.retry_count,
            message="Task queued for retry",
        )
    )
