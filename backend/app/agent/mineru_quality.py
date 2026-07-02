from __future__ import annotations

from typing import Any

from app.agent.domain_skill import CollisionWarningSkill


def build_mineru_quality_profile(
    *,
    parse_summary: dict[str, Any],
    cdm_clean: dict[str, Any],
    fields: list[dict[str, Any]],
    skill: CollisionWarningSkill,
) -> dict[str, Any]:
    required = skill.required_cdm_keys
    found = [key for key in required if cdm_clean.get(key) not in (None, "")]
    total = len(required) or 1
    field_coverage = len(found) / total
    evidence_coverage = _evidence_coverage(fields)
    fallback_level = _fallback_level(parse_summary)
    quality_grade = _quality_grade(field_coverage, evidence_coverage, fallback_level)

    profile = {
        "parser_source": parse_summary.get("source") or "unknown",
        "extractor_source": parse_summary.get("extractor_source") or "unknown",
        "parse_status": parse_summary.get("parse_status") or "unknown",
        "fallback_level": fallback_level,
        "pipeline_attempts": _pipeline_attempts(fallback_level),
        "required_fields_found": len(found),
        "required_fields_total": len(required),
        "missing_required_fields": [key for key in required if key not in found],
        "field_coverage": round(field_coverage, 4),
        "evidence_coverage": round(evidence_coverage, 4),
        "parse_completeness": round((field_coverage * 0.75) + (evidence_coverage * 0.25), 4),
        "quality_grade": quality_grade,
    }
    profile["recovery_summary"] = _recovery_summary(profile)
    return profile


def _evidence_coverage(fields: list[dict[str, Any]]) -> float:
    if not fields:
        return 0.0
    with_evidence = [
        field
        for field in fields
        if isinstance(field.get("evidence"), dict)
        and field["evidence"].get("source")
        and field["evidence"].get("page") is not None
    ]
    return len(with_evidence) / len(fields)


def _fallback_level(parse_summary: dict[str, Any]) -> str:
    source = str(parse_summary.get("source") or "").lower()
    extractor = str(parse_summary.get("extractor_source") or "").lower()
    status = str(parse_summary.get("parse_status") or "").lower()
    haystack = " ".join([source, extractor, status])
    if "ocr" in haystack:
        return "magic_pdf_ocr"
    if "magic" in haystack:
        return "magic_pdf"
    if "pdfminer" in haystack:
        return "pdfminer_fallback"
    if "local parser" in haystack or "internal-parser" in haystack or "fallback" in haystack:
        return "local_parser_fallback"
    if "text-input" in source:
        return "text_input"
    if "mineru" in haystack or "cdm-app" in source:
        return "mineru_api"
    return "unknown"


def _pipeline_attempts(fallback_level: str) -> list[dict[str, str]]:
    stages = [
        ("MinerU API", "mineru_api"),
        ("magic-pdf txt/auto", "magic_pdf"),
        ("magic-pdf ocr", "magic_pdf_ocr"),
        ("pdfminer.six fallback", "pdfminer_fallback"),
        ("local parser fallback", "local_parser_fallback"),
    ]
    if fallback_level == "text_input":
        return [{"stage": "文本输入解析", "status": "completed"}]

    attempts: list[dict[str, str]] = []
    reached = False
    for label, level in stages:
        if level == fallback_level:
            attempts.append({"stage": label, "status": "completed"})
            reached = True
            break
        attempts.append({"stage": label, "status": "failed_or_skipped"})
    if not reached:
        attempts = [{"stage": "解析链路", "status": "unknown"}]
    return attempts


def _quality_grade(field_coverage: float, evidence_coverage: float, fallback_level: str) -> str:
    if field_coverage >= 0.95 and evidence_coverage >= 0.8 and fallback_level in {"mineru_api", "magic_pdf"}:
        return "A"
    if field_coverage >= 0.8:
        return "B"
    return "C"


def _recovery_summary(profile: dict[str, Any]) -> str:
    coverage_pct = int(round(float(profile.get("field_coverage") or 0) * 100))
    fallback_level = profile.get("fallback_level")
    if fallback_level == "mineru_api":
        prefix = "MinerU API 完成解析"
    elif fallback_level == "magic_pdf":
        prefix = "MinerU API 未完成后降级至 magic-pdf 解析"
    elif fallback_level == "magic_pdf_ocr":
        prefix = "MinerU API 未完成后降级至 magic-pdf OCR 解析"
    elif fallback_level == "pdfminer_fallback":
        prefix = "MinerU 链路不可用后降级至 pdfminer.six PDF 原文兜底"
    elif fallback_level == "local_parser_fallback":
        prefix = "MinerU 链路不可用后降级至本地解析兜底"
    elif fallback_level == "text_input":
        prefix = "文本输入未经过 PDF 版式解析"
    else:
        prefix = "解析链路状态未知"
    return f"{prefix}，字段覆盖 {coverage_pct}%，质量等级 {profile.get('quality_grade')}。"
