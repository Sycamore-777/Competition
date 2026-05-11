from __future__ import annotations

import argparse
import asyncio
import json

from app.orchestrator.client import NodeFailed
from app.orchestrator.graph import compiled_graph, load_task_max_attempts, thread_config
from app.utils.logger import logger


async def _run(task_id: str) -> int:
    max_attempts = load_task_max_attempts(task_id)
    logger.info("[orchestrator] running task={} max_attempts={}", task_id, max_attempts)

    try:
        async with compiled_graph(max_attempts=max_attempts) as graph:
            final = await graph.ainvoke(
                {"task_id": task_id, "durations": {}, "errors": []},
                config=thread_config(task_id),
            )
    except NodeFailed as exc:
        logger.error("[orchestrator] task {} permanently failed: {}", task_id, exc)
        return 2

    summary = {
        "task_id": task_id,
        "durations": final.get("durations"),
        "error_count": len(final.get("errors") or []),
        "report": final.get("report"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run orchestrator pipeline for one task_id")
    parser.add_argument("--task-id", required=True, help="Task UUID from backend DB")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(args.task_id)))


if __name__ == "__main__":
    main()
