from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from functools import wraps
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

from app.config import settings
from app.orchestrator.client import NodeFailed, UpstreamError
from app.orchestrator.nodes import advise_node, extract_node, generate_node, parse_node
from app.orchestrator.state import PipelineState
from app.schemas.common import StepName
from app.utils.logger import logger

CHECKPOINT_DB_PATH = settings.DATA_DIR / "orchestrator_checkpoint.db"


def _step_of(fn: Callable[..., Any]) -> str:
    mapping = {
        parse_node: StepName.DOCUMENT_PARSING.value,
        extract_node: StepName.FIELD_EXTRACTION.value,
        advise_node: StepName.ACTION_ADVISORY.value,
        generate_node: StepName.RESULT_GENERATION.value,
    }
    return mapping[fn]


def with_retry(
    fn: Callable[[PipelineState], Awaitable[dict[str, Any]]],
    *,
    max_attempts: int,
    initial_interval: float = 0.5,
    backoff: float = 2.0,
    max_interval: float = 8.0,
) -> Callable[[PipelineState], Awaitable[dict[str, Any]]]:
    step = _step_of(fn)

    @wraps(fn)
    async def wrapper(state: PipelineState) -> dict[str, Any]:
        errors_delta: list[dict[str, Any]] = []
        interval = initial_interval
        last_exc: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                result = await fn(state)
                if errors_delta:
                    # preserve failed attempts via state.errors channel
                    result = {**result, "errors": errors_delta}
                return result
            except UpstreamError as exc:
                last_exc = exc
                errors_delta.append(
                    {
                        "step": step,
                        "type": type(exc).__name__,
                        "message": exc.message,
                        "attempt": attempt,
                    }
                )
                logger.warning(
                    "[orchestrator] step={} attempt={}/{} failed: {}",
                    step,
                    attempt,
                    max_attempts,
                    exc.message,
                )
                if attempt >= max_attempts:
                    break
                await asyncio.sleep(min(interval, max_interval))
                interval *= backoff

        assert last_exc is not None
        raise NodeFailed(step, last_exc)

    return wrapper


def build_graph(*, max_attempts: int = 3) -> StateGraph:
    """Build graph definition. Call `.compile(checkpointer=...)` to run."""
    g: StateGraph = StateGraph(PipelineState)

    g.add_node(StepName.DOCUMENT_PARSING.value, with_retry(parse_node, max_attempts=max_attempts))
    g.add_node(StepName.FIELD_EXTRACTION.value, with_retry(extract_node, max_attempts=max_attempts))
    g.add_node(StepName.ACTION_ADVISORY.value, with_retry(advise_node, max_attempts=max_attempts))
    g.add_node(StepName.RESULT_GENERATION.value, with_retry(generate_node, max_attempts=max_attempts))

    g.add_edge(START, StepName.DOCUMENT_PARSING.value)
    g.add_edge(StepName.DOCUMENT_PARSING.value, StepName.FIELD_EXTRACTION.value)
    g.add_edge(StepName.FIELD_EXTRACTION.value, StepName.ACTION_ADVISORY.value)
    g.add_edge(StepName.ACTION_ADVISORY.value, StepName.RESULT_GENERATION.value)
    g.add_edge(StepName.RESULT_GENERATION.value, END)

    return g


@asynccontextmanager
async def compiled_graph(
    *,
    max_attempts: int = 3,
    db_path: Path | None = None,
) -> AsyncIterator[Any]:
    """Yield a compiled graph with an async SQLite checkpointer attached.

    Usage:
        async with compiled_graph() as graph:
            await graph.ainvoke(...)
    """
    db_path = db_path or CHECKPOINT_DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)

    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
        # WAL mode mitigates writer contention when SSE server and CLI overlap.
        try:
            await saver.conn.execute("PRAGMA journal_mode=WAL")
            await saver.conn.commit()
        except Exception as exc:
            logger.warning("[orchestrator] failed to enable WAL: {}", exc)

        graph = build_graph(max_attempts=max_attempts).compile(checkpointer=saver)
        yield graph


def thread_config(task_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": task_id}}


def load_task_max_attempts(task_id: str) -> int:
    """Read strategy_config.max_retries from Task row; fall back to 3."""
    try:
        from app.database import SessionLocal
        from app.models.task import Task

        db = SessionLocal()
        try:
            task = db.query(Task).filter(Task.id == task_id).first()
            if not task or not task.strategy_config:
                return 3
            cfg = json.loads(task.strategy_config)
            return int(cfg.get("max_retries", 3)) + 1
        finally:
            db.close()
    except Exception as exc:
        logger.warning("[orchestrator] cannot load strategy_config for {}: {}", task_id, exc)
        return 3
