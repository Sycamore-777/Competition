from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.utils.mock_data import MOCK_EVIDENCE_MAP


RECOMMENDATION_LABELS = {
    "immediate_evade": "立即规避",
    "avoidance_maneuver": "建议执行规避机动",
    "orbit_maintain": "轨道维持",
    "continue_observe": "继续观测",
    "manual_review": "人工复核",
    "data_conflict_review": "数据冲突",
    "data_insufficient": "数据不足",
}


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
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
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
            evidence_text = _evidence_text(field, field_evidence)
            evidence.append(
                {
                    "field": field.get("name", ""),
                    "source": field_evidence.get("source", "collision_report.pdf"),
                    "page": int(field_evidence.get("page") or 1),
                    "paragraph": int(field_evidence.get("paragraph") or 0),
                    "text": evidence_text,
                    "confidence": field.get("confidence"),
                }
            )
    return evidence or MOCK_EVIDENCE_MAP


def _recommendation_label(value: str | None) -> str:
    return RECOMMENDATION_LABELS.get(value or "", value or "待确认")


def _evidence_text(field: dict[str, Any], field_evidence: dict[str, Any]) -> str | None:
    source_text = field_evidence.get("text")
    value = field.get("value")
    unit = field.get("unit") or ""
    if source_text and value not in (None, ""):
        return f"{source_text} = {value}{unit}"
    if source_text:
        return str(source_text)
    if value not in (None, ""):
        return f"{field.get('name', '字段')} = {value}{unit}"
    return None


def _evidence_line(item: dict[str, Any]) -> str:
    paragraph = int(item.get("paragraph") or 0)
    if paragraph > 0:
        location = f"第 {item.get('page')} 页，第 {paragraph} 段"
    else:
        location = f"第 {item.get('page')} 页，结构化抽取结果"
    text = item.get("text")
    text_part = f"，依据: {text}" if text else ""
    return f"- {item.get('field')}: 来源 {item.get('source')}，{location}{text_part}"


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
    evidence_lines = [_evidence_line(item) for item in evidence_map[:8]]
    trace_lines = [
        f"- plan_id: {agent_trace.get('plan_id')}",
        f"- tool 调用数: {len(agent_trace.get('tool_call_ids') or [])}",
    ]
    plugin_section = ""
    physics_check = action_recommendation.get("plugin_physics_check")
    if physics_check:
        physics_status = _physics_status_label(physics_check.get("status"))
        plugin_section += (
            "\n### 物理校验\n\n"
            f"- 状态: {physics_status}\n"
            f"- 说明: {physics_check.get('message')}\n"
        )
        if physics_check.get("status") in {"consistent", "conflict"}:
            plugin_section += (
                f"- CDM 最小距离: {physics_check.get('external_miss_distance_m')} m\n"
                f"- 用户 TLE 推算最小距离: {physics_check.get('calc_miss_distance_m')} m\n"
                f"- 距离差: {physics_check.get('distance_delta_m')} m\n"
                f"- TCA 差异: {physics_check.get('tca_delta_seconds')} s\n"
            )

    harness_section = _build_harness_section(action_recommendation)
    mineru_section = _build_mineru_quality_section(action_recommendation)
    evidence_chain_section = _build_evidence_chain_section(
        extracted_fields=extracted_fields,
        action_recommendation=action_recommendation,
    )

    # 缺失信息提示 (替代人工复核, 反馈给用户补充)
    missing_section = ""
    missing_info = summary.get("missing_info") if isinstance(summary, dict) else None
    if missing_info and isinstance(missing_info, dict):
        warnings = missing_info.get("warnings") or []
        if warnings:
            missing_lines = []
            for w in warnings:
                if w.get("type") == "missing_fields":
                    fields_str = "、".join(w.get("fields") or [])
                    missing_lines.append(f"- 缺失字段: {fields_str}")
                elif w.get("type") == "low_confidence":
                    missing_lines.append(f"- {w.get('reason')}")
                if w.get("hint"):
                    missing_lines.append(f"- 提示: {w.get('hint')}")
            if missing_lines:
                missing_section = "\n### 数据补充提示\n\n" + "\n".join(missing_lines) + "\n"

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
            "### 二、关键信息",
            "",
            *(field_lines or ["- 暂无字段"]),
            "",
            "### 三、风险与处置建议",
            "",
            f"- 建议类型: {_recommendation_label(action_recommendation.get('recommendation_type'))}",
            f"- 推理摘要: {action_recommendation.get('reasoning') or action_recommendation.get('reasoning_summary')}",
            *(rule_lines or ["- 暂无命中规则"]),
            mineru_section.rstrip(),
            plugin_section.rstrip(),
            harness_section.rstrip(),
            "",
            "### 四、证据映射",
            "",
            *(evidence_lines or ["- 暂无证据映射"]),
            evidence_chain_section.rstrip(),
            missing_section.rstrip(),
            "",
            "### 五、Agent 执行摘要",
            "",
            *trace_lines,
        ]
    )


def _physics_status_label(status: Any) -> str:
    return {
        "skipped": "未执行 SGP4",
        "consistent": "一致",
        "conflict": "数据冲突",
        "unavailable": "不可用",
        "insufficient_data": "数据不足",
    }.get(str(status or ""), str(status or "未知"))


def _build_harness_section(action_recommendation: dict[str, Any]) -> str:
    harness = action_recommendation.get("validation_harness")
    if not isinstance(harness, dict):
        return ""
    summary = harness.get("summary") or {}
    runs = harness.get("runs") or []
    if not runs:
        return ""
    pack = action_recommendation.get("skill_pack") or {}
    skill = action_recommendation.get("skill_profile") or harness.get("skill_profile") or {}
    lines = [
        "\n### Skill / Harness 校验摘要",
        "",
        f"- Skill Pack: {pack.get('pack_id', 'collision-warning-cdm')}",
        f"- Skill: {skill.get('name', 'collision-warning')} ({skill.get('version', 'unknown')})",
        f"- Harness 状态: {summary.get('overall_status', 'unknown')}",
    ]
    if pack.get("tool_contracts"):
        lines.append(f"- 工具契约: {', '.join(pack.get('tool_contracts') or [])}")
    for run in runs:
        lines.append(
            f"- {run.get('name')}: {run.get('status')}，{run.get('message')}"
        )
    return "\n".join(lines) + "\n"


def _build_mineru_quality_section(action_recommendation: dict[str, Any]) -> str:
    quality = action_recommendation.get("mineru_quality")
    if not isinstance(quality, dict):
        return ""
    lines = [
        "\n### MinerU 解析质量",
        "",
        f"- 质量等级: {quality.get('quality_grade', '未知')}",
        f"- 字段覆盖率: {_format_ratio(quality.get('field_coverage'))}",
        f"- 证据覆盖率: {_format_ratio(quality.get('evidence_coverage'))}",
        f"- 恢复路径: {quality.get('recovery_summary', '未记录')}",
    ]
    attempts = quality.get("pipeline_attempts") or []
    if attempts:
        lines.append("- 解析链路: " + " -> ".join(f"{item.get('stage')}({item.get('status')})" for item in attempts))
    return "\n".join(lines) + "\n"


def _build_evidence_chain_section(
    *,
    extracted_fields: list[dict[str, Any]],
    action_recommendation: dict[str, Any],
) -> str:
    if not extracted_fields:
        return ""
    rule_names = [
        str(rule.get("rule_name"))
        for rule in action_recommendation.get("matched_rules", [])
        if rule.get("rule_name")
    ]
    harness = action_recommendation.get("validation_harness") or {}
    check_names = [
        str(run.get("name"))
        for run in harness.get("runs", [])
        if run.get("name")
    ]
    if not rule_names and not check_names:
        return ""
    lines = ["\n### 字段证据链", ""]
    suffix = " -> ".join([*(rule_names or ["未命中风险规则"]), *(check_names or ["未执行 Harness"])])
    for field in extracted_fields[:8]:
        lines.append(f"- {field.get('name')} -> {suffix}")
    return "\n".join(lines) + "\n"


def _format_ratio(value: Any) -> str:
    try:
        return f"{float(value) * 100:.0f}%"
    except (TypeError, ValueError):
        return "未知"
