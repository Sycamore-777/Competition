import json
from datetime import datetime
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.task import Task
from app.schemas.common import StepName, TaskStatus


def create_task(
    db: Session,
    task_type: str,
    input_files: list[dict[str, Any]],
    input_url: Optional[str],
    strategy_config: Optional[dict[str, Any]],
) -> Task:
    step_statuses = {step.value: {"status": "wait"} for step in StepName}
    task = Task(
        id=str(uuid4()),
        task_type=task_type,
        status=TaskStatus.PENDING,
        step_statuses=json.dumps(step_statuses),
        input_files=json.dumps(input_files),
        input_url=input_url,
        strategy_config=json.dumps(strategy_config) if strategy_config else None,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_task(db: Session, task_id: str) -> Optional[Task]:
    return db.query(Task).filter(Task.id == task_id).first()


def get_all_tasks(db: Session, limit: int = 20) -> list[Task]:
    return db.query(Task).order_by(Task.created_at.desc()).limit(limit).all()


def update_task(db: Session, task_id: str, **kwargs: Any) -> Optional[Task]:
    task = get_task(db, task_id)
    if task:
        for key, value in kwargs.items():
            setattr(task, key, value)
        db.commit()
        db.refresh(task)
    return task


def reset_task_for_retry(db: Session, task_id: str) -> Optional[Task]:
    task = get_task(db, task_id)
    if not task:
        return None
    step_statuses = {step.value: {"status": "wait"} for step in StepName}
    task.status = TaskStatus.PENDING
    task.step_statuses = json.dumps(step_statuses)
    task.current_step = None
    task.error_message = None
    task.result = None
    task.retry_count += 1
    db.commit()
    db.refresh(task)
    return task
