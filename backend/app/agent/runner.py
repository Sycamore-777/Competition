from __future__ import annotations

import json
import time
import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.agent.planner import AgentPlanner
from app.agent.policy import ACTION_CONFIDENCE_MIN, FIELD_CONFIDENCE_MIN
from app.agent.schemas import (
    ArtifactPayload,
    FailPayload,
    FinalizePayload,
    ManualReviewPayload,
    StepStatusPayload,
    ToolCallPayload,
)
from app.agent.tools import AgentTools
from app.database import SessionLocal
from app.models.task import AgentPlan, AgentToolCall, ManualReviewRecord, Task, TaskArtifact
from app.schemas.common import StepName, TaskStatus
from app.utils.logger import logger


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _compact(value: Any, max_chars: int = 700) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]}...<truncated {len(text) - max_chars} chars>"


def _token_log_from_usage(source: str, usage: dict[str, Any] | None) -> dict[str, Any] | None:
    if not usage:
        return None
    return {
        "source": source,
        "model": usage.get("model"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "duration": usage.get("duration"),
    }


def _token_logs_from_output(tool: str, output: dict[str, Any]) -> list[dict[str, Any]]:
    if tool == "parse_document":
        item = _token_log_from_usage("cdm-app.extract", output.get("llm_usage"))
        return [item] if item else []
    if tool == "recommend_action":
        logs = []
        for usage in output.get("plugin_llm_usage") or []:
            item = _token_log_from_usage(
                f"disposal-plugin.{usage.get('agent') or 'agent'}",
                usage,
            )
            if item:
                logs.append(item)
        return logs
    return []


class AgentEventSink:
    async def emit(self, event: str, data: dict[str, Any]) -> None:
        return None


class QueueEventSink(AgentEventSink):
    def __init__(self):
        import asyncio

        self.queue: asyncio.Queue[dict[str, str] | None] = asyncio.Queue()

    async def emit(self, event: str, data: dict[str, Any]) -> None:
        await self.queue.put({"event": event, "data": _dump(data)})

    async def close(self) -> None:
        await self.queue.put(None)

    async def stream(self) -> AsyncIterator[dict[str, str]]:
        while True:
            item = await self.queue.get()
            if item is None:
                return
            yield item


class AgentRunner:
    def __init__(self, db: Session, sink: AgentEventSink | None = None):
        self.db = db
        self.sink = sink or AgentEventSink()
        self.tools = AgentTools(db)
        self.planner = AgentPlanner()

    async def run(self, task_id: str) -> dict[str, Any]:
        started = time.time()
        task = self._get_task(task_id)
        task.status = TaskStatus.RUNNING
        task.error_message = None
        self.db.commit()

        logger.info(
            "[agent-run] task={} event=started task_type={} retry_count={}",
            task_id,
            task.task_type,
            task.retry_count,
        )
        await self.sink.emit("agent_started", {"task_id": task_id, "model": "planner"})
        context: dict[str, Any] = {}
        tool_call_ids: list[str] = []

        try:
            task_context = await self.tools.get_task_context(task_id)
            context["task_context"] = task_context
            logger.info(
                "[agent-run] task={} event=context_loaded summary={}",
                task_id,
                _compact(
                    {
                        "task_type": task_context.get("task_type"),
                        "file_count": len(task_context.get("input_files") or []),
                        "input_url": bool(task_context.get("input_url")),
                        "strategy_config": task_context.get("strategy_config"),
                    }
                ),
            )

            await self._update_step(
                task_id,
                StepName.PLANNING.value,
                StepStatusPayload(status="running", started_at=_now(), metadata={"tool": "get_task_context"}),
            )
            planning_started = time.time()
            plan = await asyncio.to_thread(self.planner.build_plan, task_context)
            planning_duration = round(time.time() - planning_started, 2)
            self._save_plan(task_id, plan.model_dump(mode="json"))
            logger.info(
                "[agent-run] task={} event=plan_created plan_id={} source={} model={} duration={}s steps={}",
                task_id,
                plan.plan_id,
                plan.raw_plan.get("planner_source"),
                plan.model,
                planning_duration,
                _compact([step.model_dump() for step in plan.steps]),
            )
            await self._update_step(
                task_id,
                StepName.PLANNING.value,
                StepStatusPayload(
                    status="completed",
                    finished_at=_now(),
                    duration=planning_duration,
                    metadata={
                        "plan_id": plan.plan_id,
                        "planner_source": plan.raw_plan.get("planner_source"),
                        "model": plan.model,
                        "llm_usage": plan.raw_plan.get("llm_usage"),
                        "llm_model": plan.raw_plan.get("llm_model"),
                    },
                ),
            )
            await self.sink.emit(
                "plan_created",
                {"plan_id": plan.plan_id, "steps": [step.model_dump() for step in plan.steps]},
            )

            for step in plan.steps:
                logger.info(
                    "[agent-run] task={} event=step_started step={} tool={} required={}",
                    task_id,
                    step.step_name,
                    step.tool,
                    step.required,
                )
                await self._update_step(
                    task_id,
                    step.step_name,
                    StepStatusPayload(status="running", started_at=_now(), metadata={"tool": step.tool}),
                )
                await self.sink.emit(
                    "step_started",
                    {"step": step.step_name, "tool": step.tool},
                )

                call_id = f"call_{uuid4().hex[:12]}"
                tool_call_ids.append(call_id)
                input_summary = self._input_summary(step.tool, context)
                logger.info(
                    "[agent-run] task={} event=tool_call_started call_id={} step={} tool={} input={}",
                    task_id,
                    call_id,
                    step.step_name,
                    step.tool,
                    _compact(input_summary),
                )
                await self.sink.emit(
                    "tool_call_started",
                    {"tool_call_id": call_id, "tool_name": step.tool, "step": step.step_name},
                )
                call_started = time.time()
                try:
                    output = await self._execute_tool(
                        task_id=task_id,
                        tool=step.tool,
                        context=context,
                        agent_trace={"plan_id": plan.plan_id, "tool_call_ids": tool_call_ids},
                        total_time_seconds=round(time.time() - started, 2),
                    )
                except Exception as exc:
                    duration = round(time.time() - call_started, 2)
                    logger.exception(
                        "[agent-run] task={} event=tool_call_failed call_id={} step={} tool={} duration={}s error={}",
                        task_id,
                        call_id,
                        step.step_name,
                        step.tool,
                        duration,
                        exc,
                    )
                    await self._record_tool_call(
                        task_id,
                        ToolCallPayload(
                            tool_call_id=call_id,
                            plan_id=plan.plan_id,
                            tool_name=step.tool,
                            step_name=step.step_name,
                            input_summary=input_summary,
                            output_summary={},
                            status="failed",
                            duration=duration,
                            error=str(exc),
                        ),
                    )
                    await self.sink.emit(
                        "tool_call_failed",
                        {"tool_call_id": call_id, "tool_name": step.tool, "error": str(exc), "retryable": False},
                    )
                    await self._fail(task_id, FailPayload(error=str(exc), step=step.step_name))
                    raise

                duration = round(time.time() - call_started, 2)
                output_summary = self._output_summary(step.tool, output)
                token_logs = _token_logs_from_output(step.tool, output)
                if token_logs:
                    output_summary["token_usage"] = token_logs
                logger.info(
                    "[agent-run] task={} event=tool_call_completed call_id={} step={} tool={} duration={}s output={}",
                    task_id,
                    call_id,
                    step.step_name,
                    step.tool,
                    duration,
                    _compact(output_summary),
                )
                await self._record_tool_call(
                    task_id,
                    ToolCallPayload(
                        tool_call_id=call_id,
                        plan_id=plan.plan_id,
                        tool_name=step.tool,
                        step_name=step.step_name,
                        input_summary=input_summary,
                        output_summary=output_summary,
                        status="completed",
                        duration=duration,
                    ),
                )
                await self.sink.emit(
                    "tool_call_completed",
                    {
                        "tool_call_id": call_id,
                        "tool_name": step.tool,
                        "duration": duration,
                        "output_summary": output_summary,
                    },
                )

                self._store_output(step.tool, context, output)
                await self._save_artifact(task_id, step.tool, output)
                await self._update_step(
                    task_id,
                    step.step_name,
                    StepStatusPayload(status="completed", finished_at=_now(), duration=duration, metadata={"tool": step.tool}),
                )
                logger.info(
                    "[agent-run] task={} event=step_completed step={} tool={} duration={}s",
                    task_id,
                    step.step_name,
                    step.tool,
                    duration,
                )
                await self.sink.emit("step_completed", {"step": step.step_name, "duration": duration})

                review = self._manual_review_reason(context)
                if review:
                    logger.warning(
                        "[agent-run] task={} event=manual_review_required reason={} detail={}",
                        task_id,
                        review["reason"],
                        _compact(review["detail"]),
                    )
                    payload = ManualReviewPayload(
                        reason=review["reason"],
                        detail=review["detail"],
                        suggested_action="请人工确认关键字段或处置建议后重试任务",
                    )
                    await self._manual_review(task_id, payload)
                    await self.sink.emit("manual_review_required", payload.model_dump())
                    return {"task_id": task_id, "status": TaskStatus.MANUAL_REVIEW}

            report = context.get("report", {})
            trace_summary = {
                "plan_id": plan.plan_id,
                "tool_call_count": len(tool_call_ids),
                "manual_review": False,
            }
            await self._finalize(
                task_id,
                FinalizePayload(result=report, agent_trace_summary=trace_summary),
            )
            logger.info(
                "[agent-run] task={} event=finalized status=completed total_elapsed={}s report_path={} trace={}",
                task_id,
                round(time.time() - started, 2),
                report.get("report_path"),
                _compact(trace_summary),
            )
            await self.sink.emit(
                "done",
                {
                    "task_id": task_id,
                    "report_path": report.get("report_path"),
                    "summary": report.get("summary", {}),
                    "total_elapsed": round(time.time() - started, 2),
                },
            )
            return {"task_id": task_id, "status": TaskStatus.COMPLETED, "report": report}
        except Exception as exc:
            logger.error("[agent] task {} failed: {}", task_id, exc)
            logger.exception(
                "[agent-run] task={} event=failed total_elapsed={}s error={}",
                task_id,
                round(time.time() - started, 2),
                exc,
            )
            await self.sink.emit("error", {"error": str(exc), "type": type(exc).__name__})
            return {"task_id": task_id, "status": TaskStatus.FAILED, "error": str(exc)}

    def _get_task(self, task_id: str) -> Task:
        task = self.db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise RuntimeError("Task not found")
        return task

    async def _execute_tool(
        self,
        task_id: str,
        tool: str,
        context: dict[str, Any],
        agent_trace: dict[str, Any],
        total_time_seconds: float,
    ) -> dict[str, Any]:
        if tool == "parse_document":
            return await self.tools.parse_document(task_id, context)
        if tool == "extract_event_fields":
            return await self.tools.extract_event_fields(task_id, context)
        if tool == "recommend_action":
            return await self.tools.recommend_action(task_id, context)
        if tool == "generate_report":
            return await self.tools.generate_report(task_id, context, agent_trace, total_time_seconds)
        if tool == "get_task_context":
            return await self.tools.get_task_context(task_id)
        raise RuntimeError(f"Unknown tool: {tool}")

    def _save_plan(self, task_id: str, payload: dict[str, Any]) -> None:
        plan = AgentPlan(
            id=payload["plan_id"],
            task_id=task_id,
            model=payload.get("model") or "fixed-plan",
            goal=payload["goal"],
            steps_json=_dump(payload["steps"]),
            raw_plan_json=_dump(payload.get("raw_plan") or {}),
        )
        self.db.merge(plan)
        self.db.commit()
        logger.debug("[agent-run] task={} event=plan_saved plan_id={}", task_id, payload["plan_id"])

    async def _update_step(self, task_id: str, step_name: str, payload: StepStatusPayload) -> None:
        task = self._get_task(task_id)
        statuses = json.loads(task.step_statuses) if task.step_statuses else {}
        statuses.setdefault(step_name, {})
        statuses[step_name] = payload.model_dump()
        task.step_statuses = _dump(statuses)
        if payload.status == "running":
            task.status = TaskStatus.RUNNING
            task.current_step = step_name
        elif task.current_step == step_name:
            task.current_step = None
        self.db.commit()
        logger.debug(
            "[agent-run] task={} event=step_status_updated step={} status={} duration={}",
            task_id,
            step_name,
            payload.status,
            payload.duration,
        )

    async def _record_tool_call(self, task_id: str, payload: ToolCallPayload) -> None:
        call = AgentToolCall(
            id=payload.tool_call_id,
            task_id=task_id,
            plan_id=payload.plan_id,
            tool_name=payload.tool_name,
            step_name=payload.step_name,
            input_summary_json=_dump(payload.input_summary),
            output_summary_json=_dump(payload.output_summary),
            status=payload.status,
            duration=payload.duration,
            error=payload.error,
            finished_at=datetime.now(timezone.utc).replace(tzinfo=None)
            if payload.status in {"completed", "failed"}
            else None,
        )
        self.db.merge(call)
        self.db.commit()
        logger.debug(
            "[agent-run] task={} event=tool_call_recorded call_id={} status={}",
            task_id,
            payload.tool_call_id,
            payload.status,
        )

    async def _save_artifact(self, task_id: str, tool: str, output: dict[str, Any]) -> None:
        artifact_type = {
            "parse_document": "parsed_document",
            "extract_event_fields": "extracted_fields",
            "recommend_action": "action_recommendation",
            "generate_report": "report",
        }.get(tool)
        if not artifact_type:
            return
        summary = self._output_summary(tool, output)
        artifact = TaskArtifact(
            task_id=task_id,
            artifact_type=artifact_type,
            name=artifact_type.replace("_", " ").title(),
            ref=output.get("doc_id") or output.get("report_path"),
            storage_path=output.get("report_path"),
            summary_json=_dump(summary),
        )
        self.db.add(artifact)
        self.db.commit()
        logger.info(
            "[agent-run] task={} event=artifact_saved type={} ref={} summary={}",
            task_id,
            artifact_type,
            artifact.ref,
            _compact(summary),
        )
        await self.sink.emit(
            "artifact_saved",
            {"artifact_type": artifact_type, "ref": artifact.ref, "summary": summary},
        )

    async def _manual_review(self, task_id: str, payload: ManualReviewPayload) -> None:
        record = ManualReviewRecord(
            task_id=task_id,
            reason=payload.reason,
            detail_json=_dump({**payload.detail, "suggested_action": payload.suggested_action}),
        )
        task = self._get_task(task_id)
        statuses = json.loads(task.step_statuses) if task.step_statuses else {}
        statuses[StepName.MANUAL_REVIEW.value] = {
            "status": "running",
            "started_at": _now(),
            "finished_at": None,
            "duration": None,
            "error": None,
            "metadata": {"reason": payload.reason, "detail": payload.detail},
        }
        task.status = TaskStatus.MANUAL_REVIEW
        task.current_step = StepName.MANUAL_REVIEW.value
        task.step_statuses = _dump(statuses)
        task.error_message = payload.reason
        self.db.add(record)
        self.db.commit()
        logger.info(
            "[agent-run] task={} event=manual_review_saved record_id={} reason={}",
            task_id,
            record.id,
            payload.reason,
        )

    async def _finalize(self, task_id: str, payload: FinalizePayload) -> None:
        task = self._get_task(task_id)
        statuses = json.loads(task.step_statuses) if task.step_statuses else {}
        statuses[StepName.FINALIZATION.value] = {
            "status": "completed",
            "started_at": _now(),
            "finished_at": _now(),
            "duration": 0,
            "error": None,
            "metadata": payload.agent_trace_summary,
        }
        task.status = TaskStatus.COMPLETED
        task.current_step = None
        task.step_statuses = _dump(statuses)
        task.result = _dump({**payload.result, "agent_trace_summary": payload.agent_trace_summary})
        task.error_message = None
        self.db.commit()
        logger.debug("[agent-run] task={} event=result_written", task_id)

    async def _fail(self, task_id: str, payload: FailPayload) -> None:
        task = self._get_task(task_id)
        task.status = TaskStatus.FAILED
        task.current_step = None
        task.error_message = payload.error
        self.db.commit()
        logger.info(
            "[agent-run] task={} event=failed_saved step={} error={}",
            task_id,
            payload.step,
            payload.error,
        )

    def _input_summary(self, tool: str, context: dict[str, Any]) -> dict[str, Any]:
        if tool == "parse_document":
            files = context.get("task_context", {}).get("input_files", [])
            return {"file_count": len(files), "files": [item.get("original_name") for item in files]}
        if tool == "extract_event_fields":
            return {"doc_id": context.get("parsed_document", {}).get("doc_id")}
        if tool == "recommend_action":
            fields = context.get("extracted_fields", {}).get("fields", [])
            return {"field_count": len(fields)}
        if tool == "generate_report":
            return {"has_recommendation": bool(context.get("action_recommendation"))}
        if tool == "get_task_context":
            return {"task_id": context.get("task_context", {}).get("task_id")}
        return {}

    def _output_summary(self, tool: str, output: dict[str, Any]) -> dict[str, Any]:
        if tool == "parse_document":
            summary = {"doc_id": output.get("doc_id"), "pages": output.get("pages"), **(output.get("summary") or {})}
            if output.get("cdm_clean"):
                summary["cdm_clean"] = output.get("cdm_clean")
            if output.get("llm_usage"):
                summary["llm_usage"] = output.get("llm_usage")
            return summary
        if tool == "extract_event_fields":
            return {
                "field_count": len(output.get("fields") or []),
                "missing_fields": output.get("missing_fields") or [],
                "overall_confidence": output.get("overall_confidence"),
            }
        if tool == "recommend_action":
            validation = output.get("cdm_validation") or {}
            return {
                "recommendation_type": output.get("recommendation_type"),
                "confidence": output.get("confidence"),
                "manual_review_required": output.get("manual_review_required", False),
                "manual_review_reason": output.get("manual_review_reason"),
                "validation_valid": validation.get("valid") if validation else None,
                "validation_error_count": len(validation.get("error_list") or []) if validation else 0,
                "validation_errors": (validation.get("error_list") or [])[:8] if validation else [],
                "plugin_llm_usage": output.get("plugin_llm_usage") or [],
                "plugin_status": output.get("plugin_status") or ("completed" if output.get("plugin_analysis_report") else "not_used"),
                "plugin_error": output.get("plugin_error"),
            }
        if tool == "generate_report":
            return {"report_path": output.get("report_path"), "summary": output.get("summary")}
        if tool == "get_task_context":
            return {
                "task_type": output.get("task_type"),
                "file_count": len(output.get("input_files") or []),
                "current_status": output.get("current_status"),
            }
        return {}

    def _store_output(self, tool: str, context: dict[str, Any], output: dict[str, Any]) -> None:
        if tool == "parse_document":
            context["parsed_document"] = output
        elif tool == "get_task_context":
            context["task_context"] = output
        elif tool == "extract_event_fields":
            context["extracted_fields"] = output
        elif tool == "recommend_action":
            context["action_recommendation"] = output
        elif tool == "generate_report":
            context["report"] = output

    def _manual_review_reason(self, context: dict[str, Any]) -> dict[str, Any] | None:
        extracted = context.get("extracted_fields")
        if extracted:
            missing = extracted.get("missing_fields") or []
            confidence = float(extracted.get("overall_confidence") or 0)
            if missing:
                return {"reason": "字段抽取缺失关键字段", "detail": {"missing_fields": missing}}
            if confidence < FIELD_CONFIDENCE_MIN:
                return {
                    "reason": "字段抽取整体置信度不足",
                    "detail": {"overall_confidence": confidence, "threshold": FIELD_CONFIDENCE_MIN},
                }
        action = context.get("action_recommendation")
        if action:
            confidence = float(action.get("confidence") or 0)
            if action.get("manual_review_required"):
                validation = action.get("cdm_validation") or {}
                cdm_clean = (
                    context.get("extracted_fields", {}).get("cdm_clean")
                    or context.get("parsed_document", {}).get("cdm_clean")
                    or {}
                )
                return {
                    "reason": action.get("manual_review_reason") or "处置建议要求人工复核",
                    "detail": {
                        "recommendation_type": action.get("recommendation_type"),
                        "confidence": action.get("confidence"),
                        "cdm_clean": cdm_clean,
                        "cdm_validation": validation,
                        "validation_errors": validation.get("error_list") or [],
                        "review_focus": _review_focus(validation.get("error_list") or []),
                    },
                }
            if confidence < ACTION_CONFIDENCE_MIN:
                return {
                    "reason": "处置建议置信度不足",
                    "detail": {"confidence": confidence, "threshold": ACTION_CONFIDENCE_MIN},
                }
        return None


def _review_focus(errors: list[dict[str, Any]]) -> list[str]:
    if not errors:
        return ["确认处置建议是否需要人工批准"]
    focus: list[str] = []
    for error in errors[:8]:
        field = error.get("field") or "unknown"
        msg = error.get("msg") or "字段校验未通过"
        focus.append(f"{field}: {msg}")
    return focus


async def run_agent_task(task_id: str) -> None:
    db = SessionLocal()
    try:
        await AgentRunner(db).run(task_id)
    finally:
        db.close()


def start_agent_task(task_id: str) -> None:
    async def _run_detached() -> None:
        await run_agent_task(task_id)

    asyncio.create_task(_run_detached())


async def stream_agent_task(task_id: str) -> AsyncIterator[dict[str, str]]:
    sink = QueueEventSink()
    db = SessionLocal()

    import asyncio

    async def _work() -> None:
        try:
            await AgentRunner(db, sink).run(task_id)
        finally:
            db.close()
            await sink.close()

    task = asyncio.create_task(_work())
    try:
        async for item in sink.stream():
            yield item
    finally:
        if not task.done():
            task.cancel()
