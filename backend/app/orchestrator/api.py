from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from app.config import settings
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
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/orchestrator/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "checkpoint_db": str(CHECKPOINT_DB_PATH)}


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
    return EventSourceResponse(_run_and_stream(task_id, request), ping=15)


@app.get("/orchestrator/tasks/{task_id}/state")
async def get_state(task_id: str) -> dict[str, Any]:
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
