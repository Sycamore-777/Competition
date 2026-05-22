from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.agent.policy import ALLOWED_TOOLS, DEFAULT_PLAN_STEPS
from app.agent.prompts import PLAN_USER_PROMPT, SYSTEM_PROMPT
from app.agent.schemas import AgentPlanPayload, AgentPlanStep, ManualReviewPolicy
from app.config import settings
from app.utils.logger import logger


def _usage_to_dict(usage: Any) -> dict[str, Any]:
    if usage is None:
        return {}
    if hasattr(usage, "model_dump"):
        return usage.model_dump()
    if hasattr(usage, "dict"):
        return usage.dict()
    if isinstance(usage, dict):
        return usage
    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }


class AgentPlanner:
    def build_plan(self, task_context: dict[str, Any]) -> AgentPlanPayload:
        started = time.time()
        generated = self._try_llm_plan(task_context)
        elapsed = round(time.time() - started, 2)
        if not generated:
            if settings.LLM_PLAN_REQUIRED:
                raise RuntimeError("LLM plan is required but generation failed")
            generated = {
                "goal": "完成碰撞预警文档解析并生成处置建议",
                "steps": DEFAULT_PLAN_STEPS,
                "manual_review_policy": {
                    "missing_key_fields": True,
                    "min_field_confidence": 0.7,
                    "min_action_confidence": 0.7,
                },
                "planner_source": "fixed_fallback",
            }
            logger.info("[agent] planner source=fixed_fallback elapsed={}s", elapsed)
        else:
            generated.setdefault("planner_source", "llm")
            logger.info(
                "[agent] planner source=llm model={} elapsed={}s",
                settings.LLM_MODEL,
                elapsed,
            )

        steps = []
        for index, step in enumerate(generated.get("steps", []), start=1):
            normalized = self._normalize_step(step, index)
            if normalized and normalized.get("tool") in ALLOWED_TOOLS:
                steps.append(AgentPlanStep(**normalized))
        if not steps:
            steps = [AgentPlanStep(**step) for step in DEFAULT_PLAN_STEPS]

        manual_review_policy = generated.get("manual_review_policy")
        if not isinstance(manual_review_policy, dict):
            manual_review_policy = {}

        return AgentPlanPayload(
            plan_id=f"plan_{uuid4().hex[:12]}",
            model=settings.LLM_MODEL or "fixed-plan",
            goal=generated.get("goal") or "完成碰撞预警文档解析并生成处置建议",
            steps=steps,
            raw_plan=generated,
            manual_review_policy=ManualReviewPolicy(**manual_review_policy),
            created_at=datetime.now(timezone.utc),
        )

    def _try_llm_plan(self, task_context: dict[str, Any]) -> dict[str, Any] | None:
        api_key = os.getenv(settings.LLM_API_KEY_ENV) or getattr(settings, settings.LLM_API_KEY_ENV, None)
        if not api_key or not settings.LLM_MODEL:
            return None

        try:
            if settings.LLM_API_STYLE == "chat_completions":
                return self._chat_completions_plan(task_context, api_key)
            return self._responses_plan(task_context, api_key)
        except Exception as exc:
            logger.warning("[agent] LLM plan failed, fallback to fixed plan: {}", exc)
            return None

    def _responses_plan(self, task_context: dict[str, Any], api_key: str) -> dict[str, Any] | None:
        try:
            from openai import OpenAI

            client = OpenAI(base_url=settings.LLM_BASE_URL, api_key=api_key)
            response = client.responses.create(
                model=settings.LLM_MODEL,
                input=[
                    {"role": "system", "content": [{"type": "input_text", "text": SYSTEM_PROMPT}]},
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_text",
                                "text": f"{PLAN_USER_PROMPT}\n任务上下文：{json.dumps(task_context, ensure_ascii=False)}",
                            }
                        ],
                    },
                ],
            )
            text = getattr(response, "output_text", "") or ""
            parsed = self._parse_json_text(text)
            if parsed is not None:
                parsed["llm_usage"] = _usage_to_dict(getattr(response, "usage", None))
                parsed["llm_model"] = getattr(response, "model", None) or settings.LLM_MODEL
            return parsed
        except ImportError:
            logger.warning("[agent] openai package is not installed; fallback to fixed plan")
            return None

    def _chat_completions_plan(self, task_context: dict[str, Any], api_key: str) -> dict[str, Any] | None:
        import httpx

        payload: dict[str, Any] = {
            "model": settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"{PLAN_USER_PROMPT}\n任务上下文：{json.dumps(task_context, ensure_ascii=False)}",
                },
            ],
            "temperature": 0.1,
            "max_tokens": settings.LLM_MAX_TOKENS,
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        if settings.LLM_REASONING_EFFORT:
            payload["reasoning_effort"] = settings.LLM_REASONING_EFFORT

        url = f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=settings.LLM_TIMEOUT_SECONDS) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        choices = data.get("choices") or []
        if not choices:
            return None
        message = choices[0].get("message") or {}
        parsed = self._parse_json_text(message.get("content") or "")
        if parsed is not None:
            parsed["llm_usage"] = _usage_to_dict(data.get("usage") or {})
            parsed["llm_model"] = data.get("model") or settings.LLM_MODEL
        return parsed

    def _parse_json_text(self, text: str) -> dict[str, Any] | None:
        cleaned = text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned.replace("```json", "", 1).strip()
        elif cleaned.startswith("```"):
            cleaned = cleaned.replace("```", "", 1).strip()
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0].strip()
        return json.loads(cleaned)

    def _normalize_step(self, step: dict[str, Any], index: int) -> dict[str, Any] | None:
        tool = step.get("tool") or step.get("tool_name")
        if not tool:
            return None
        default_step_names = {
            "parse_document": "document_parsing",
            "extract_event_fields": "field_extraction",
            "recommend_action": "action_advisory",
            "generate_report": "report_generation",
            "get_task_context": "context_loading",
        }
        description = (
            step.get("description")
            or step.get("goal")
            or step.get("action")
            or step.get("task")
            or f"执行工具 {tool}"
        )
        return {
            "step_name": step.get("step_name") or step.get("name") or default_step_names.get(tool) or f"step_{index}",
            "tool": tool,
            "description": description,
            "required": bool(step.get("required", True)),
        }
