from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from app.config import settings
from app.agent.runner import run_agent_task, start_agent_task
from app.database import SessionLocal
from app.models.task import AgentPlan, AgentToolCall, ManualReviewRecord, Task, TaskArtifact
from app.orchestrator.client import NodeFailed
from app.orchestrator.graph import (
    CHECKPOINT_DB_PATH,
    compiled_graph,
    load_task_max_attempts,
    thread_config,
)
from app.schemas.common import StepName
from app.utils.logger import logger

NODE_NAMES = {s.value for s in StepName}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("[orchestrator] starting, checkpoint_db={}", CHECKPOINT_DB_PATH)
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    yield
    logger.info("[orchestrator] shutting down")


app = FastAPI(title="Collision Warning Orchestrator (MVP)", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/orchestrator/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "checkpoint_db": str(CHECKPOINT_DB_PATH)}


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def _initial_state(task_id: str) -> dict[str, Any]:
    return {
        "task_id": task_id,
        "durations": {},
        "errors": [],
    }


async def _run_and_stream(task_id: str, request: Request) -> AsyncIterator[dict[str, str]]:
    started = time.time()
    max_attempts = load_task_max_attempts(task_id)
    config = thread_config(task_id)
    initial = _initial_state(task_id)

    yield {
        "event": "pipeline_started",
        "data": json.dumps(
            {"task_id": task_id, "max_attempts": max_attempts, "nodes": list(NODE_NAMES)},
            ensure_ascii=False,
        ),
    }

    try:
        async with compiled_graph(max_attempts=max_attempts) as graph:
            async for ev in graph.astream_events(initial, config=config, version="v2"):
                if await request.is_disconnected():
                    logger.info("[orchestrator] client disconnected for task {}", task_id)
                    return

                kind = ev.get("event")
                name = ev.get("name")
                if name not in NODE_NAMES:
                    continue

                if kind == "on_chain_start":
                    yield {
                        "event": "step_started",
                        "data": json.dumps({"step": name}, ensure_ascii=False),
                    }
                elif kind == "on_chain_end":
                    output = (ev.get("data") or {}).get("output") or {}
                    durations = output.get("durations") or {}
                    errors = output.get("errors") or []
                    yield {
                        "event": "step_completed",
                        "data": json.dumps(
                            {
                                "step": name,
                                "duration": durations.get(name),
                                "retried": len([e for e in errors if e.get("step") == name]),
                            },
                            ensure_ascii=False,
                        ),
                    }

            snapshot = await graph.aget_state(config)
            values = snapshot.values if snapshot else {}
            yield {
                "event": "done",
                "data": json.dumps(
                    {
                        "task_id": task_id,
                        "total_elapsed": round(time.time() - started, 3),
                        "report": values.get("report"),
                        "durations": values.get("durations"),
                        "error_count": len(values.get("errors") or []),
                    },
                    ensure_ascii=False,
                ),
            }
    except NodeFailed as exc:
        logger.error("[orchestrator] task {} failed at step {}: {}", task_id, exc.step, exc.cause)
        yield {
            "event": "error",
            "data": json.dumps(
                {"step": exc.step, "error": str(exc.cause), "type": type(exc.cause).__name__},
                ensure_ascii=False,
            ),
        }
    except asyncio.CancelledError:
        logger.info("[orchestrator] stream cancelled for task {}", task_id)
        raise
    except Exception as exc:
        logger.exception("[orchestrator] unexpected error for task {}", task_id)
        yield {
            "event": "error",
            "data": json.dumps({"error": str(exc), "type": type(exc).__name__}, ensure_ascii=False),
        }


@app.get("/orchestrator/tasks/{task_id}/stream")
async def stream_task(task_id: str, request: Request) -> EventSourceResponse:
    if settings.ORCHESTRATION_MODE == "agent":
        return EventSourceResponse(_stream_agent_state(task_id, request), ping=15)
    return EventSourceResponse(_run_and_stream(task_id, request), ping=15)


@app.get("/orchestrator/tasks/{task_id}/state")
async def get_state(task_id: str) -> dict[str, Any]:
    if settings.ORCHESTRATION_MODE == "agent":
        state = _load_agent_state(task_id)
        if not state:
            raise HTTPException(status_code=404, detail="no agent state for this task_id")
        return state
    max_attempts = load_task_max_attempts(task_id)
    async with compiled_graph(max_attempts=max_attempts) as graph:
        snapshot = await graph.aget_state(thread_config(task_id))
        if snapshot is None or not snapshot.values:
            raise HTTPException(status_code=404, detail="no checkpoint for this task_id")
        return {
            "task_id": task_id,
            "values": snapshot.values,
            "next": list(snapshot.next or []),
        }


@app.post("/orchestrator/tasks/{task_id}/run")
async def run_task(task_id: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
    if settings.ORCHESTRATION_MODE == "agent":
        start_agent_task(task_id)
        return {"task_id": task_id, "status": "queued", "mode": "agent"}
    max_attempts = load_task_max_attempts(task_id)
    async with compiled_graph(max_attempts=max_attempts) as graph:
        final = await graph.ainvoke(_initial_state(task_id), config=thread_config(task_id))
    return {"task_id": task_id, "status": "completed", "mode": "legacy", "values": final}


async def _stream_agent_state(task_id: str, request: Request) -> AsyncIterator[dict[str, str]]:
    started = time.time()
    emitted_step_started: set[str] = set()
    emitted_step_completed: set[str] = set()
    emitted_calls: set[tuple[str, str]] = set()
    emitted_artifacts: set[str] = set()
    plan_emitted = False
    manual_review_emitted = False

    yield {
        "event": "agent_started",
        "data": json.dumps({"task_id": task_id, "model": settings.OPENAI_MODEL or "fixed-plan"}, ensure_ascii=False),
    }

    while True:
        if await request.is_disconnected():
            logger.info("[orchestrator] client disconnected for task {}", task_id)
            return

        state = _load_agent_state(task_id)
        if not state:
            await asyncio.sleep(0.5)
            continue

        if state.get("plan") and not plan_emitted:
            plan = state["plan"]
            yield {
                "event": "plan_created",
                "data": json.dumps(
                    {"plan_id": plan.get("plan_id"), "steps": plan.get("steps", [])},
                    ensure_ascii=False,
                ),
            }
            plan_emitted = True

        steps = state.get("steps") or {}
        for step_name, step in steps.items():
            if (
                isinstance(step, dict)
                and step.get("status") == "running"
                and step_name not in emitted_step_started
            ):
                emitted_step_started.add(step_name)
                yield {
                    "event": "step_started",
                    "data": json.dumps(
                        {
                            "step": step_name,
                            "tool": (step.get("metadata") or {}).get("tool"),
                            "started_at": step.get("started_at"),
                        },
                        ensure_ascii=False,
                    ),
                }

        if _step_status(steps, StepName.PLANNING.value) == "completed" and StepName.PLANNING.value not in emitted_step_completed:
            emitted_step_started.add(StepName.PLANNING.value)
            emitted_step_completed.add(StepName.PLANNING.value)
            planning = steps.get(StepName.PLANNING.value) or {}
            yield {
                "event": "step_completed",
                "data": json.dumps(
                    {"step": StepName.PLANNING.value, "duration": planning.get("duration")},
                    ensure_ascii=False,
                ),
            }

        for call in state.get("tool_calls") or []:
            call_id = call.get("tool_call_id")
            step_name = call.get("step_name")
            step = steps.get(step_name) or {}
            if step_name and step_name not in emitted_step_started:
                emitted_step_started.add(step_name)
                yield {
                    "event": "step_started",
                    "data": json.dumps(
                        {
                            "step": step_name,
                            "tool": call.get("tool_name"),
                            "started_at": step.get("started_at"),
                        },
                        ensure_ascii=False,
                    ),
                }

            start_key = (call_id, "started")
            done_key = (call_id, call.get("status"))
            if start_key not in emitted_calls:
                emitted_calls.add(start_key)
                yield {
                    "event": "tool_call_started",
                    "data": json.dumps(
                        {
                            "tool_call_id": call_id,
                            "tool_name": call.get("tool_name"),
                            "step": call.get("step_name"),
                        },
                        ensure_ascii=False,
                    ),
                }
            if call.get("status") == "completed" and done_key not in emitted_calls:
                emitted_calls.add(done_key)
                yield {
                    "event": "tool_call_completed",
                    "data": json.dumps(
                        {
                            "tool_call_id": call_id,
                            "tool_name": call.get("tool_name"),
                            "step": call.get("step_name"),
                            "duration": call.get("duration"),
                            "output_summary": call.get("output_summary"),
                        },
                        ensure_ascii=False,
                    ),
                }
                if step_name and _step_status(steps, step_name) == "completed" and step_name not in emitted_step_completed:
                    emitted_step_completed.add(step_name)
                    yield {
                        "event": "step_completed",
                        "data": json.dumps(
                            {"step": step_name, "duration": step.get("duration")},
                            ensure_ascii=False,
                        ),
                    }
            elif call.get("status") == "failed" and done_key not in emitted_calls:
                emitted_calls.add(done_key)
                yield {
                    "event": "tool_call_failed",
                    "data": json.dumps(
                        {
                            "tool_call_id": call_id,
                            "tool_name": call.get("tool_name"),
                            "error": call.get("error"),
                            "retryable": False,
                        },
                        ensure_ascii=False,
                    ),
                }

        if _step_status(steps, StepName.FINALIZATION.value) == "completed" and StepName.FINALIZATION.value not in emitted_step_completed:
            emitted_step_started.add(StepName.FINALIZATION.value)
            emitted_step_completed.add(StepName.FINALIZATION.value)
            finalization = steps.get(StepName.FINALIZATION.value) or {}
            yield {
                "event": "step_completed",
                "data": json.dumps(
                    {"step": StepName.FINALIZATION.value, "duration": finalization.get("duration")},
                    ensure_ascii=False,
                ),
            }

        for artifact in state.get("artifacts") or []:
            artifact_id = artifact.get("artifact_id")
            if artifact_id and artifact_id not in emitted_artifacts:
                emitted_artifacts.add(artifact_id)
                yield {
                    "event": "artifact_saved",
                    "data": json.dumps(
                        {
                            "artifact_type": artifact.get("artifact_type"),
                            "ref": artifact.get("ref"),
                            "summary": artifact.get("summary"),
                        },
                        ensure_ascii=False,
                    ),
                }

        if state.get("status") == "manual_review" and state.get("manual_review") and not manual_review_emitted:
            manual_review_emitted = True
            yield {
                "event": "manual_review_required",
                "data": json.dumps(state["manual_review"], ensure_ascii=False),
            }
            return

        if state.get("status") == "completed":
            result = _load_task_result(task_id)
            yield {
                "event": "done",
                "data": json.dumps(
                    {
                        "task_id": task_id,
                        "total_elapsed": round(time.time() - started, 2),
                        "report_path": result.get("report_path"),
                        "summary": result.get("summary", result.get("report_summary", {})),
                    },
                    ensure_ascii=False,
                ),
            }
            return

        if state.get("status") == "failed":
            yield {
                "event": "error",
                "data": json.dumps(
                    {"error": "; ".join(state.get("errors") or []) or "任务失败", "type": "AgentFailed"},
                    ensure_ascii=False,
                ),
            }
            return

        await asyncio.sleep(0.5)


def _step_status(steps: dict[str, Any], step_name: str) -> str | None:
    step = steps.get(step_name)
    if not isinstance(step, dict):
        return None
    return step.get("status")


def _load_task_result(task_id: str) -> dict[str, Any]:
    db = SessionLocal()
    try:
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            return {}
        return _json_loads(task.result, {})
    finally:
        db.close()


def _load_agent_state(task_id: str) -> dict[str, Any] | None:
    db = SessionLocal()
    try:
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            return None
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
        return {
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
    finally:
        db.close()
