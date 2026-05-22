from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.utils.mock_data import MOCK_EVIDENCE_MAP


def build_report(
    task_id: str,
    extracted_fields: list[dict[str, Any]],
    action_recommendation: dict[str, Any],
    agent_trace: dict[str, Any],
    total_time_seconds: float | None = None,
) -> dict[str, Any]:
    evidence_map = _build_evidence_map(extracted_fields)
    conclusion = _recommendation_label(action_recommendation.get("recommendation_type"))
    confidence = float(action_recommendation.get("confidence") or 0)
    event_id = _field_value(extracted_fields, "事件编号") or _field_value(extracted_fields, "conjunction_id") or task_id[:8]

    summary = {
        "title": "空间碰撞预警处置分析简报",
        "event_id": event_id,
        "conclusion": conclusion,
        "confidence": confidence,
        "total_time_seconds": round(total_time_seconds or 0, 2),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    markdown = _build_markdown(
        summary=summary,
        extracted_fields=extracted_fields,
        action_recommendation=action_recommendation,
        evidence_map=evidence_map,
        agent_trace=agent_trace,
    )

    report = {
        "task_id": task_id,
        "extracted_fields": extracted_fields,
        "action_recommendation": action_recommendation,
        "evidence_map": evidence_map,
        "summary": summary,
        "report_markdown": markdown,
        "agent_trace_summary": {
            "plan_id": agent_trace.get("plan_id"),
            "tool_call_count": len(agent_trace.get("tool_call_ids") or []),
            "manual_review": False,
        },
    }

    report_dir = settings.DATA_DIR / "report"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{task_id}.json"
    report["report_path"] = str(report_path)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def _field_value(fields: list[dict[str, Any]], name: str) -> Any:
    for field in fields:
        if field.get("name") == name:
            return field.get("value")
    return None


def _build_evidence_map(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evidence = []
    for field in fields:
        field_evidence = field.get("evidence")
        if isinstance(field_evidence, dict):
            evidence.append(
                {
                    "field": field.get("name", ""),
                    "source": field_evidence.get("source", "collision_report.pdf"),
                    "page": int(field_evidence.get("page") or 1),
                    "paragraph": int(field_evidence.get("paragraph") or 0),
                }
            )
    return evidence or MOCK_EVIDENCE_MAP


def _recommendation_label(value: str | None) -> str:
    labels = {
        "immediate_evade": "立即规避",
        "avoidance_maneuver": "建议执行规避机动",
        "continue_observe": "继续观测",
        "manual_review": "人工复核",
    }
    return labels.get(value or "", value or "待确认")


def _build_markdown(
    summary: dict[str, Any],
    extracted_fields: list[dict[str, Any]],
    action_recommendation: dict[str, Any],
    evidence_map: list[dict[str, Any]],
    agent_trace: dict[str, Any],
) -> str:
    field_lines = [
        f"- {field.get('name')}: {field.get('value')}{field.get('unit', '')}"
        for field in extracted_fields[:12]
    ]
    rule_lines = [
        f"- {rule.get('rule_name')}: {rule.get('actual')} / 阈值 {rule.get('threshold', rule.get('condition', ''))}"
        for rule in action_recommendation.get("matched_rules", [])[:8]
    ]
    evidence_lines = [
        f"- {item.get('field')}: 第 {item.get('page')} 页，第 {item.get('paragraph')} 段"
        for item in evidence_map[:8]
    ]
    trace_lines = [
        f"- plan_id: {agent_trace.get('plan_id')}",
        f"- tool 调用数: {len(agent_trace.get('tool_call_ids') or [])}",
    ]
    plugin_report = action_recommendation.get("plugin_analysis_report")
    plugin_section = ""
    if plugin_report:
        plugin_section = f"\n### 物理校验插件输出\n\n```text\n{plugin_report}\n```\n"

    return "\n".join(
        [
            "## 空间碰撞预警处置分析简报",
            "",
            "### 一、事件概览",
            "",
            f"- 事件编号: {summary.get('event_id')}",
            f"- 核心结论: {summary.get('conclusion')}",
            f"- 置信度: {float(summary.get('confidence') or 0):.2f}",
            "",
            "### 二、关键字段",
            "",
            *(field_lines or ["- 暂无字段"]),
            "",
            "### 三、风险与处置建议",
            "",
            f"- 建议类型: {action_recommendation.get('recommendation_type')}",
            f"- 推理摘要: {action_recommendation.get('reasoning') or action_recommendation.get('reasoning_summary')}",
            *(rule_lines or ["- 暂无命中规则"]),
            plugin_section.rstrip(),
            "",
            "### 四、证据映射",
            "",
            *(evidence_lines or ["- 暂无证据映射"]),
            "",
            "### 五、Agent 执行摘要",
            "",
            *trace_lines,
        ]
    )
