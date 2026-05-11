import json
import time
from typing import Any

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.pipeline.action_advisor import ActionAdvisorStep
from app.pipeline.document_parser import DocumentParserStep
from app.pipeline.field_extractor import FieldExtractorStep
from app.pipeline.result_generator import ResultGeneratorStep
from app.schemas.common import StepName, TaskStatus
from app.utils.logger import logger

PIPELINE_STEPS = [
    DocumentParserStep(),
    FieldExtractorStep(),
    ActionAdvisorStep(),
    ResultGeneratorStep(),
]


def _update_task(
    db: Session,
    task_id: str,
    **kwargs: Any,
) -> None:
    from app.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return
    for key, value in kwargs.items():
        setattr(task, key, value)
    db.commit()


def _get_step_statuses(task: Any) -> dict[str, Any]:
    raw = task.step_statuses
    if raw:
        return json.loads(raw)
    return {step.value: {"status": "wait"} for step in StepName}


def _save_step_statuses(db: Session, task_id: str, statuses: dict[str, Any]) -> None:
    from app.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if task:
        task.step_statuses = json.dumps(statuses)
        db.commit()


async def run_pipeline(task_id: str) -> None:
    """Run the full pipeline for a task. Called as a BackgroundTask."""
    db = SessionLocal()
    try:
        from app.models.task import Task

        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            logger.error("[{}] Task not found", task_id)
            return

        _update_task(db, task_id, status=TaskStatus.RUNNING)
        step_statuses = _get_step_statuses(task)
        context: dict[str, Any] = {}
        pipeline_start = time.time()

        for step in PIPELINE_STEPS:
            step_name = step.step_name
            step_enum = StepName(step_name)
            step_start = time.time()

            step_statuses[step_name] = {
                "status": "running",
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "finished_at": None,
                "duration": None,
                "error": None,
            }
            _update_task(
                db,
                task_id,
                current_step=step_enum,
            )
            _save_step_statuses(db, task_id, step_statuses)

            try:
                context = await step.execute(task_id, context)
                step_duration = round(time.time() - step_start, 2)
                step_statuses[step_name] = {
                    "status": "completed",
                    "started_at": step_statuses[step_name]["started_at"],
                    "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "duration": step_duration,
                    "error": None,
                }
                _save_step_statuses(db, task_id, step_statuses)
                logger.info("[{}] Step {} completed in {}s", task_id, step_name, step_duration)
            except Exception as e:
                step_duration = round(time.time() - step_start, 2)
                step_statuses[step_name] = {
                    "status": "failed",
                    "started_at": step_statuses[step_name]["started_at"],
                    "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "duration": step_duration,
                    "error": str(e),
                }
                _save_step_statuses(db, task_id, step_statuses)

                strategy = {}
                try:
                    strategy = json.loads(task.strategy_config) if task.strategy_config else {}
                except Exception:
                    pass

                retry_count = task.retry_count
                max_retries = strategy.get("max_retries", 3)
                auto_retry = strategy.get("auto_retry", True)

                if auto_retry and retry_count < max_retries:
                    logger.warning(
                        "[{}] Step {} failed, retrying ({}/{}): {}",
                        task_id, step_name, retry_count + 1, max_retries, e,
                    )
                    _update_task(
                        db,
                        task_id,
                        retry_count=retry_count + 1,
                        error_message=f"Step {step_name} failed: {e}",
                    )
                    # Reset failed step status and retry
                    step_statuses[step_name] = {"status": "wait"}
                    _save_step_statuses(db, task_id, step_statuses)
                    # Retry from the beginning of the failed step
                    context = await step.execute(task_id, context)
                    step_duration = round(time.time() - step_start, 2)
                    step_statuses[step_name] = {
                        "status": "completed",
                        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "duration": step_duration,
                        "error": None,
                    }
                    _save_step_statuses(db, task_id, step_statuses)
                else:
                    logger.error("[{}] Step {} failed permanently: {}", task_id, step_name, e)
                    _update_task(
                        db,
                        task_id,
                        status=TaskStatus.FAILED,
                        error_message=f"Step {step_name} failed: {e}",
                    )
                    return

        total_elapsed = round(time.time() - pipeline_start, 2)
        context["total_elapsed"] = total_elapsed

        result_data = {
            "extracted_fields": context.get("extracted_fields", []),
            "action_recommendation": context.get("action_recommendation", {}),
            "evidence_map": context.get("evidence_map", []),
            "report_summary": context.get("report_summary", {}),
            "report_path": context.get("report_path"),
        }

        _update_task(
            db,
            task_id,
            status=TaskStatus.COMPLETED,
            current_step=None,
            result=json.dumps(result_data, ensure_ascii=False),
        )
        logger.info("[{}] Pipeline completed in {}s", task_id, total_elapsed)

    except Exception as e:
        logger.error("[{}] Pipeline error: {}", task_id, e)
        _update_task(
            db,
            task_id,
            status=TaskStatus.FAILED,
            error_message=str(e),
        )
    finally:
        db.close()
