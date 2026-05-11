import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.schemas.common import APIResponse, TaskStatus
from app.schemas.task import (
    TaskCreateResponse,
    TaskRetryResponse,
    TaskResultResponse,
    TaskStatusResponse,
)
from app.services.pipeline_service import run_pipeline
from app.services.task_service import (
    create_task,
    get_all_tasks,
    get_task,
    reset_task_for_retry,
)
from app.utils.logger import logger

router = APIRouter()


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
            "original_name": f.filename,
            "stored_path": "",
            "file_type": Path(f.filename).suffix.lower() if f.filename else "",
            "size": len(content),
        }
        input_files_meta.append(file_meta)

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
        fname = input_files_meta[i]["original_name"]
        if fname:
            dest = task_dir / fname
            dest.write_bytes(content)
            input_files_meta[i]["stored_path"] = str(dest)
    task.input_files = json.dumps(input_files_meta)
    db.commit()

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
            summary=result.get("report_summary", {}),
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
