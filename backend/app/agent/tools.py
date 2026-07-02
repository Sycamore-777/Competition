from __future__ import annotations

import re
import json
from typing import Any
from pathlib import Path

from sqlalchemy.orm import Session

from app.agent.domain_skill import CollisionWarningSkill, load_collision_warning_skill
from app.agent.mineru_quality import build_mineru_quality_profile
from app.agent.prompts import CDM_EXTRACTION_SYSTEM_PROMPT, CDM_EXTRACTION_USER_PROMPT
from app.agent.policy import FIELD_ALIASES
from app.agent.report_builder import build_report
from app.agent.skill_pack import AgentSkillPack, load_collision_warning_skill_pack
from app.agent.tool_client import ToolClient
from app.agent.validation_harness import ValidationHarness
from app.config import settings
from app.models.task import Task
from app.utils.mock_data import MOCK_PARSED_DOCUMENT


PLUGIN_STATUS_LABELS = {
    "completed": "已完成",
    "timeout": "调用超时",
    "unavailable": "不可用",
    "failed": "调用失败",
    "not_used": "未启用",
    "skipped": "未执行",
}

CDM_KEY_ALIASES = {
    "primary_object": "primary_object_name",
    "primary_object_name": "primary_object_name",
    "object1_name": "primary_object_name",
    "object_1_name": "primary_object_name",
    "object1_object_name": "primary_object_name",
    "secondary_object": "secondary_object_name",
    "secondary_object_name": "secondary_object_name",
    "collision_object": "secondary_object_name",
    "object2_name": "secondary_object_name",
    "object_2_name": "secondary_object_name",
    "object2_object_name": "secondary_object_name",
    "primary_norad": "primary_norad_id",
    "primary_norad_id": "primary_norad_id",
    "primary_norad_cat_id": "primary_norad_id",
    "object1_norad_cat_id": "primary_norad_id",
    "secondary_norad": "secondary_norad_id",
    "secondary_norad_id": "secondary_norad_id",
    "secondary_norad_cat_id": "secondary_norad_id",
    "object2_norad_cat_id": "secondary_norad_id",
    "tca": "tca_utc",
    "tca_utc": "tca_utc",
    "miss_distance": "miss_distance_m",
    "miss_distance_m": "miss_distance_m",
    "miss_distance_km": "miss_distance_m",
    "minimum_distance": "miss_distance_m",
    "min_distance": "miss_distance_m",
    "collision_probability": "collision_probability",
    "pc": "collision_probability",
    "probability_of_collision": "collision_probability",
    "relative_speed": "relative_speed_mps",
    "relative_speed_mps": "relative_speed_mps",
    "relative_speed_kmps": "relative_speed_mps",
    "relative_reference_frame": "reference_frame",
    "reference_frame": "reference_frame",
    "covariance": "covariance_present",
    "covariance_present": "covariance_present",
}


class AgentTools:
    def __init__(
        self,
        db: Session,
        client: ToolClient | None = None,
        skill: CollisionWarningSkill | None = None,
        skill_pack: AgentSkillPack | None = None,
    ):
        self.db = db
        self.client = client or ToolClient()
        self.skill_pack = skill_pack or load_collision_warning_skill_pack()
        self.skill = skill or self.skill_pack.domain_skill

    async def get_task_context(self, task_id: str) -> dict[str, Any]:
        task = self.db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise RuntimeError("Task not found")
        import json

        return {
            "task_id": task.id,
            "task_type": task.task_type,
            "input_files": json.loads(task.input_files) if task.input_files else [],
            "input_url": task.input_url,
            "strategy_config": json.loads(task.strategy_config) if task.strategy_config else {},
            "current_status": task.status,
        }

    async def parse_document(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        input_files = context.get("task_context", {}).get("input_files", [])
        cdm_result = await self._try_cdm_app_parse(input_files)
        if cdm_result:
            cdm_clean = _normalize_cdm_clean(cdm_result.get("cdm_clean") or {})
            raw_text = _raw_text_from_parse_result(cdm_result)
            if raw_text and _missing_cdm_key_fields(cdm_clean, self.skill):
                extracted_from_text = _extract_cdm_from_text(
                    raw_text,
                    source=_parse_text_source(cdm_result, input_files),
                )
                cdm_clean = _merge_cdm_clean(cdm_clean, extracted_from_text)
            tle_sets = _extract_tles_from_input_files(input_files)
            if tle_sets:
                cdm_clean["tle_sets"] = tle_sets
            extractor_sources = _extractor_sources(
                cdm_result.get("extractor_source"),
                cdm_clean.get("_extractor_source"),
            )
            summary = {
                "source": "cdm-app",
                "parse_status": cdm_result.get("parse_status"),
                "field_count": _cdm_field_count(cdm_clean),
                "extractor_source": extractor_sources,
                "pages": cdm_result.get("pages"),
            }
            mineru_quality = build_mineru_quality_profile(
                parse_summary=summary,
                cdm_clean=cdm_clean,
                fields=_cdm_clean_to_fields(cdm_clean),
                skill=self.skill,
            )
            return {
                "doc_id": cdm_result.get("cdm_app_task_id") or cdm_result.get("task_id"),
                "pages": None,
                "parsed_document_ref": cdm_result.get("cdm_app_task_id") or cdm_result.get("task_id"),
                "summary": summary,
                "mineru_quality": mineru_quality,
                "warnings": cdm_result.get("warnings", []),
                "cdm_clean": cdm_clean,
                "cdm_app_task_id": cdm_result.get("cdm_app_task_id"),
                "llm_usage": cdm_result.get("llm_usage"),
                "raw_text": raw_text,
            }
        text_result = _try_parse_text_inputs(task_id, input_files)
        if text_result:
            return text_result
        pdf_text_result = _try_parse_pdf_text_inputs(task_id, input_files, self.skill)
        if pdf_text_result:
            return pdf_text_result
        try:
            data = await self.client.post(
                "/parser/parse",
                task_id,
                {
                    "files": [
                        {"path": item.get("stored_path"), "type": item.get("file_type")}
                        for item in input_files
                    ],
                    "options": {"keep_layout": True, "extract_tables": True, "extract_images": False},
                },
            )
        except Exception:
            data = {"doc_id": MOCK_PARSED_DOCUMENT["doc_id"], "pages": len(MOCK_PARSED_DOCUMENT["pages"])}
        summary = {
            "text_blocks": sum(len(page.get("paragraphs", [])) for page in MOCK_PARSED_DOCUMENT["pages"]),
            "tables": sum(len(page.get("tables", [])) for page in MOCK_PARSED_DOCUMENT["pages"]),
            "source": "internal-parser",
            "parse_status": "fallback",
            "extractor_source": "local parser fallback",
            "pages": data.get("pages", len(MOCK_PARSED_DOCUMENT["pages"])),
        }
        raw_text = _raw_text_from_parse_result(data)
        cdm_clean = _extract_cdm_from_text(raw_text, source="internal-parser") if raw_text else {}
        if cdm_clean:
            summary["field_count"] = _cdm_field_count(cdm_clean)
            summary["extractor_source"] = _extractor_sources(
                summary["extractor_source"],
                cdm_clean.get("_extractor_source"),
            )
        return {
            "doc_id": data.get("doc_id", MOCK_PARSED_DOCUMENT["doc_id"]),
            "pages": data.get("pages", len(MOCK_PARSED_DOCUMENT["pages"])),
            "parsed_document_ref": data.get("doc_id", MOCK_PARSED_DOCUMENT["doc_id"]),
            "summary": summary,
            "mineru_quality": build_mineru_quality_profile(
                parse_summary=summary,
                cdm_clean=cdm_clean,
                fields=_cdm_clean_to_fields(cdm_clean),
                skill=self.skill,
            ),
            "warnings": data.get("warnings", []),
            "cdm_clean": cdm_clean,
            "raw_text": raw_text,
        }

    async def extract_event_fields(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        cdm_clean = _normalize_cdm_clean(context.get("parsed_document", {}).get("cdm_clean") or {})
        if cdm_clean:
            fields = _cdm_clean_to_fields(cdm_clean)
            missing = _missing_cdm_key_fields(cdm_clean, self.skill)
            return {
                "fields": fields,
                "missing_fields": missing,
                "overall_confidence": 0.95 if not missing else 0.65,
                "cdm_clean": cdm_clean,
            }

        doc_id = context.get("parsed_document", {}).get("doc_id")
        try:
            data = await self.client.post(
                "/extractor/event",
                task_id,
                {
                    "doc_id": doc_id,
                    "target_fields": [
                        "primary_object",
                        "secondary_object",
                        "tca",
                        "miss_distance",
                        "collision_probability",
                        "reference_frame",
                        "covariance",
                    ],
                },
            )
        except Exception:
            return {
                "fields": [],
                "missing_fields": [
                    "primary_object",
                    "secondary_object",
                    "tca",
                    "miss_distance",
                    "collision_probability",
                ],
                "overall_confidence": 0.0,
                "warnings": ["字段抽取服务不可用，未使用示例数据回填。"],
            }
        fields = data.get("fields", data) if isinstance(data, dict) else data
        normalized_fields = [_normalize_field(field) for field in fields]
        present = {FIELD_ALIASES.get(field.get("name"), field.get("name")) for field in normalized_fields}
        missing = [
            name
            for name in ["primary_object", "secondary_object", "tca", "miss_distance", "collision_probability"]
            if name not in present
        ]
        return {
            "fields": normalized_fields,
            "missing_fields": data.get("missing_fields", missing) if isinstance(data, dict) else missing,
            "overall_confidence": float(data.get("overall_confidence", 0.87)) if isinstance(data, dict) else 0.87,
        }

    async def recommend_action(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        cdm_clean = context.get("extracted_fields", {}).get("cdm_clean") or context.get("parsed_document", {}).get("cdm_clean")
        fields = _fields_with_cdm_clean_fallback(context.get("extracted_fields", {}).get("fields", []), cdm_clean)
        harness_report = await ValidationHarness(self.client, self.skill).run(task_id, cdm_clean or {}, fields)
        cdm_schema_run = _harness_run(harness_report, "cdm_schema")
        sgp4_run = _harness_run(harness_report, "sgp4_physics")

        # 直接使用本地规则推荐. Skill profile 提供阈值与规则名, 让风险口径可配置.
        recommendation = _rule_based_recommendation(fields, self.skill)
        recommendation["skill_pack"] = self.skill_pack.summary()
        recommendation["skill_profile"] = self.skill.summary()
        recommendation["validation_harness"] = harness_report
        mineru_quality = (
            context.get("parsed_document", {}).get("mineru_quality")
            or context.get("extracted_fields", {}).get("mineru_quality")
        )
        if mineru_quality:
            recommendation["mineru_quality"] = mineru_quality

        validation = cdm_schema_run.get("output") if cdm_schema_run else None
        if isinstance(validation, dict):
            recommendation["cdm_validation"] = validation
            if not validation.get("valid"):
                recommendation["reasoning"] = (
                    f"{recommendation.get('reasoning', '')} CDM 校验发现 "
                    f"{len(validation.get('error_list') or [])} 个问题，已在报告中标注，任务继续完成。"
                )

        plugin_data = sgp4_run.get("output") if sgp4_run else None
        if sgp4_run and sgp4_run.get("status") == "skipped":
            recommendation["plugin_status"] = "skipped"
            recommendation["plugin_status_label"] = _plugin_status_label("skipped")
            recommendation["plugin_error"] = sgp4_run.get("message")
            recommendation["plugin_physics_check"] = {
                "status": "skipped",
                "message": sgp4_run.get("message"),
                "missing": (sgp4_run.get("details") or {}).get("missing", []),
            }
            recommendation["plugin_final_suggestion"] = "未执行 SGP4，按已抽取 CDM 字段输出处置建议"
            recommendation["reasoning"] = (
                f"{recommendation.get('reasoning', '')} {sgp4_run.get('message')}。"
            )
        elif isinstance(plugin_data, dict) and plugin_data.get("analysis_report"):
            recommendation["plugin_analysis_report"] = plugin_data["analysis_report"]
            recommendation["plugin_llm_usage"] = plugin_data.get("llm_usage") or []
            recommendation["plugin_status"] = "completed"
            recommendation["plugin_status_label"] = _plugin_status_label("completed")
            recommendation["plugin_physics_check"] = plugin_data.get("physics_check")
            recommendation["plugin_final_suggestion"] = plugin_data.get("final_suggestion")
            recommendation["plugin_commander_summary"] = plugin_data.get("commander_summary")
            recommendation["plugin_llm_error"] = plugin_data.get("llm_error")
            recommendation = _reconcile_plugin_physics(recommendation, self.skill)
            recommendation["reasoning"] = f"{recommendation.get('reasoning', '')} 已结合物理校验插件输出。"
        if isinstance(plugin_data, dict) and plugin_data.get("_plugin_status") and plugin_data.get("_plugin_status") != "completed":
            recommendation["plugin_status"] = plugin_data.get("_plugin_status")
            recommendation["plugin_error"] = plugin_data.get("_plugin_error")
            recommendation["plugin_status_label"] = _plugin_status_label(plugin_data.get("_plugin_status"))
            recommendation["reasoning"] = (
                f"{recommendation.get('reasoning', '')} 物理校验插件"
                f"{recommendation['plugin_status_label']}，{_plugin_error_hint(plugin_data.get('_plugin_error'))}"
                "已使用规则/校验结果继续生成处置建议。"
            )
        return recommendation

    async def _try_cdm_app_parse(self, input_files: list[dict[str, Any]]) -> dict[str, Any] | None:
        for item in input_files:
            parsed = await self.client.parse_cdm_pdf(item.get("stored_path") or "")
            if parsed:
                return parsed
        return None

    async def generate_report(
        self,
        task_id: str,
        context: dict[str, Any],
        agent_trace: dict[str, Any],
        total_time_seconds: float,
    ) -> dict[str, Any]:
        return build_report(
            task_id=task_id,
            extracted_fields=context.get("extracted_fields", {}).get("fields", []),
            action_recommendation=context.get("action_recommendation", {}),
            agent_trace=agent_trace,
            total_time_seconds=total_time_seconds,
        )


def _normalize_field(field: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(field)
    normalized.setdefault("unit", "")
    normalized.setdefault("confidence", 0.9)
    if "evidence" not in normalized:
        normalized["evidence"] = {"source": "collision_report.pdf", "page": 1, "paragraph": 0}
    return normalized


def _field_map(fields: list[dict[str, Any]]) -> dict[str, Any]:
    return {str(field.get("name")): field.get("value") for field in fields}


def _field_item(fields: list[dict[str, Any]], name: str, skill: CollisionWarningSkill | None = None) -> dict[str, Any] | None:
    aliases = _field_aliases(skill)
    target = aliases.get(name, name)
    for field in fields:
        field_name = str(field.get("name"))
        if field_name == name or aliases.get(field_name, field_name) == target:
            return field
    return None


def _field_aliases(skill: CollisionWarningSkill | None = None) -> dict[str, str]:
    if skill:
        return {**FIELD_ALIASES, **skill.field_aliases}
    return FIELD_ALIASES


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    text = text.replace("×10⁻³", "e-3").replace("×10^-3", "e-3")
    try:
        return float(text)
    except ValueError:
        return None


def _distance_to_meters(value: Any, unit: str | None = None) -> float | None:
    number = _as_float(value)
    if number is None:
        return None
    normalized_unit = (unit or "").strip().lower()
    if normalized_unit in {"km", "公里", "千米"}:
        return number * 1000
    return number


def _value_and_unit(value: Any, unit: Any = None) -> tuple[Any, str | None]:
    if isinstance(value, dict):
        extracted_value = (
            value.get("value")
            if value.get("value") is not None
            else value.get("amount")
            if value.get("amount") is not None
            else value.get("distance")
        )
        extracted_unit = value.get("unit") or value.get("units") or unit
        return extracted_value, str(extracted_unit) if extracted_unit is not None else None
    if isinstance(value, str):
        match = re.search(r"(-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(km/s|m/s|km|公里|千米|m|米|%)?", value, re.I)
        if match:
            return match.group(1), match.group(2) or (str(unit) if unit is not None else None)
    return value, str(unit) if unit is not None else None


def _distance_value_to_meters(value: Any, unit: Any = None) -> float | None:
    distance_value, distance_unit = _value_and_unit(value, unit)
    return _distance_to_meters(distance_value, distance_unit)


def _speed_value_to_mps(value: Any, unit: Any = None) -> float | None:
    speed_value, speed_unit = _value_and_unit(value, unit)
    number = _as_float(speed_value)
    if number is None:
        return None
    normalized_unit = (speed_unit or "").strip().lower()
    if normalized_unit in {"km/s", "kmps", "公里/秒", "千米/秒"}:
        return number * 1000
    return number


def _probability_value(value: Any) -> float | None:
    probability_value, probability_unit = _value_and_unit(value)
    number = _as_float(probability_value)
    if number is None:
        return None
    if (probability_unit or "").strip() == "%":
        return number / 100
    if isinstance(value, str) and value.strip().endswith("%"):
        return number / 100
    return number


def _bool_value(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in {"true", "yes", "y", "1", "包含", "有", "present", "supplied"}:
        return True
    if text in {"false", "no", "n", "0", "不包含", "无", "absent", "missing"}:
        return False
    return None


def _format_probability(value: float | None) -> str:
    if value is None:
        return "未知"
    return f"{value:.2e}"


def _format_distance(value_m: float | None) -> str:
    if value_m is None:
        return "未知"
    if value_m >= 1000:
        return f"{value_m / 1000:.3g} km"
    number = f"{value_m:.1f}".rstrip("0").rstrip(".")
    return f"{number} m"


def _raw_text_from_parse_result(result: dict[str, Any]) -> str:
    candidates = [
        result.get("raw_text"),
        result.get("text"),
        result.get("content"),
        result.get("markdown"),
        result.get("raw_markdown"),
        result.get("document_text"),
    ]
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate
    pages = result.get("pages")
    if isinstance(pages, list):
        chunks: list[str] = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            page_text = page.get("text") or page.get("content")
            if isinstance(page_text, str) and page_text.strip():
                chunks.append(page_text)
            for paragraph in page.get("paragraphs") or []:
                if isinstance(paragraph, str) and paragraph.strip():
                    chunks.append(paragraph)
                elif isinstance(paragraph, dict) and isinstance(paragraph.get("text"), str):
                    chunks.append(paragraph["text"])
        return "\n".join(chunks).strip()
    return ""


def _cdm_field_count(cdm_clean: dict[str, Any]) -> int:
    cdm_clean = _normalize_cdm_clean(cdm_clean)
    return len([key for key in cdm_clean if not key.startswith("_")])


def _parse_text_source(result: dict[str, Any], input_files: list[dict[str, Any]]) -> str:
    source = result.get("source") or result.get("filename") or result.get("file_name")
    if source:
        return str(source)
    names = [str(item.get("original_name") or Path(str(item.get("stored_path") or "")).name) for item in input_files]
    names = [name for name in names if name and name != "."]
    return " + ".join(names) if names else "cdm-parser"


def _canonical_cdm_key(key: Any) -> str:
    text = str(key).strip()
    return CDM_KEY_ALIASES.get(text.lower(), text)


def _normalize_cdm_clean(cdm: dict[str, Any] | None) -> dict[str, Any]:
    if not cdm:
        return {}

    normalized: dict[str, Any] = {}
    distance_unit = (
        cdm.get("miss_distance_unit")
        or cdm.get("minimum_distance_unit")
        or cdm.get("distance_unit")
    )
    speed_unit = cdm.get("relative_speed_unit") or cdm.get("speed_unit")

    for raw_key, raw_value in cdm.items():
        if raw_value in (None, ""):
            continue
        key = str(raw_key).strip()
        canonical_key = _canonical_cdm_key(key)

        if key.startswith("_"):
            normalized[key] = raw_value
            continue
        if canonical_key in {"tle_sets", "message_id", "conjunction_id"}:
            normalized.setdefault(canonical_key, raw_value)
            continue
        if canonical_key in {"primary_object_name", "secondary_object_name", "reference_frame", "tca_utc"}:
            normalized.setdefault(canonical_key, str(raw_value).strip())
            continue
        if canonical_key in {"primary_norad_id", "secondary_norad_id"}:
            normalized.setdefault(canonical_key, str(raw_value).strip())
            continue
        if canonical_key == "miss_distance_m":
            unit = "km" if key.lower().endswith("_km") else distance_unit
            meters = _distance_value_to_meters(raw_value, unit)
            if meters is not None:
                normalized[canonical_key] = meters
            continue
        if canonical_key == "relative_speed_mps":
            unit = "km/s" if key.lower().endswith("_kmps") else speed_unit
            speed = _speed_value_to_mps(raw_value, unit)
            if speed is not None:
                normalized[canonical_key] = speed
            continue
        if canonical_key == "collision_probability":
            probability = _probability_value(raw_value)
            if probability is not None:
                normalized[canonical_key] = probability
            continue
        if canonical_key == "covariance_present":
            present = _bool_value(raw_value)
            if present is not None:
                normalized[canonical_key] = present
            continue
        if canonical_key not in normalized:
            normalized[canonical_key] = raw_value

    return normalized


def _merge_cdm_clean(base: dict[str, Any], extracted: dict[str, Any]) -> dict[str, Any]:
    merged = _normalize_cdm_clean(base)
    for key, value in _normalize_cdm_clean(extracted).items():
        if key.startswith("_"):
            if value not in (None, ""):
                merged[key] = value
            continue
        if merged.get(key) in (None, "") and value not in (None, ""):
            merged[key] = value
    return merged


def _extractor_sources(primary: Any, supplemental: Any) -> str:
    sources: list[str] = []
    for value in (primary, supplemental):
        if value in (None, ""):
            continue
        text = str(value)
        if text not in sources:
            sources.append(text)
    return " + ".join(sources) if sources else "unknown"


def _try_parse_text_inputs(task_id: str, input_files: list[dict[str, Any]]) -> dict[str, Any] | None:
    text_chunks: list[tuple[str, str]] = []
    for item in input_files:
        loaded = _read_text_input_file(item)
        if loaded:
            text_chunks.append(loaded)

    if not text_chunks:
        return None

    source = " + ".join(source for source, _text in text_chunks)
    text = "\n\n".join(chunk for _source, chunk in text_chunks)
    cdm_clean = _extract_cdm_from_text(text, source=source)
    return {
        "doc_id": f"text-{task_id}",
        "pages": 1,
        "parsed_document_ref": f"text-{task_id}",
        "summary": {
            "source": "text-input",
            "field_count": _cdm_field_count(cdm_clean),
            "extractor_source": "text-pattern",
        },
        "warnings": [] if cdm_clean else ["文本中未识别到 CDM 关键字段。"],
        "cdm_clean": cdm_clean,
        "raw_text": text,
    }


def _try_parse_pdf_text_inputs(
    task_id: str,
    input_files: list[dict[str, Any]],
    skill: CollisionWarningSkill,
) -> dict[str, Any] | None:
    text_chunks: list[tuple[str, str]] = []
    for item in input_files:
        loaded = _read_pdf_text_input_file(item)
        if loaded:
            text_chunks.append(loaded)

    if not text_chunks:
        return None

    source = " + ".join(source for source, _text in text_chunks)
    text = "\n\n".join(chunk for _source, chunk in text_chunks)
    cdm_clean = _extract_cdm_from_text(text, source=source)
    summary = {
        "source": "pdf-text-fallback",
        "field_count": _cdm_field_count(cdm_clean),
        "extractor_source": _extractor_sources("pdfminer.six fallback", cdm_clean.get("_extractor_source")),
        "parse_status": "fallback",
        "pages": None,
    }
    fields = _cdm_clean_to_fields(cdm_clean)
    return {
        "doc_id": f"pdf-text-{task_id}",
        "pages": None,
        "parsed_document_ref": f"pdf-text-{task_id}",
        "summary": summary,
        "mineru_quality": build_mineru_quality_profile(
            parse_summary=summary,
            cdm_clean=cdm_clean,
            fields=fields,
            skill=skill,
        ),
        "warnings": [] if cdm_clean else ["PDF 文本兜底未识别到 CDM 关键字段。"],
        "cdm_clean": cdm_clean,
        "raw_text": text,
    }


def _extract_cdm_from_text(text: str, *, source: str = "text-input") -> dict[str, Any]:
    regex_cdm = _extract_cdm_from_text_regex(text, source=source)
    llm_cdm = _extract_cdm_with_llm(text)
    if not llm_cdm:
        return _normalize_cdm_clean(regex_cdm)

    cdm = _normalize_cdm_clean({
        key: value
        for key, value in llm_cdm.items()
        if value not in (None, "")
    })
    cdm["_evidence_source"] = source
    cdm["_extractor_source"] = "llm"
    for key, value in _normalize_cdm_clean(regex_cdm).items():
        if key == "tle_sets" or key.startswith("_"):
            cdm.setdefault(key, value)
        elif cdm.get(key) in (None, "") and value not in (None, ""):
            cdm[key] = value
    return _normalize_cdm_clean(cdm)


def _extract_cdm_from_text_regex(text: str, *, source: str = "text-input") -> dict[str, Any]:
    compact = _compact_cdm_text(text)
    dense = _dense_cdm_text(compact)
    cdm: dict[str, Any] = {
        "_evidence_source": source,
        "_extractor_source": "regex",
    }

    message_id = _first_match(compact, r"\b(CDM-\d{8}-\d+)\b")
    if message_id:
        cdm["message_id"] = message_id
    conjunction_id = _first_match(compact, r"\b(CONJ-[A-Z0-9-]+)\b")
    if conjunction_id:
        cdm["conjunction_id"] = conjunction_id

    quoted_pair = re.search(r"空间碎片[“\"]([^”\"]+)[”\"]与(?:测试)?卫星[“\"]([^”\"]+)[”\"]", dense)
    if quoted_pair:
        cdm["primary_object_name"] = quoted_pair.group(1)
        cdm["secondary_object_name"] = quoted_pair.group(2)

    object1 = re.search(r"OBJECT\s*1.*?OBJECT_NAME\s*[:：]\s*([^\r\n]+).*?OBJECT1_NORAD_CAT_ID\s*[:：]\s*(\d+)", text, re.I | re.S)
    object2 = re.search(r"OBJECT\s*2.*?OBJECT_NAME\s*[:：]\s*([^\r\n]+).*?OBJECT2_NORAD_CAT_ID\s*[:：]\s*(\d+)", text, re.I | re.S)
    if object1:
        cdm["primary_object_name"] = object1.group(1).strip()
        cdm["primary_norad_id"] = object1.group(2).strip()
    if object2:
        cdm["secondary_object_name"] = object2.group(1).strip()
        cdm["secondary_norad_id"] = object2.group(2).strip()

    chinese_primary = re.search(r"主目标[:：]([^，。]+)，NORAD编号(\d+)", dense)
    chinese_secondary = re.search(r"(?:交会目标|碰撞对象)[:：]([^，。]+)，NORAD编号(\d+)", dense)
    if chinese_primary:
        cdm.setdefault("primary_object_name", chinese_primary.group(1).strip())
        cdm.setdefault("primary_norad_id", chinese_primary.group(2).strip())
    if chinese_secondary:
        cdm.setdefault("secondary_object_name", chinese_secondary.group(1).strip())
        cdm.setdefault("secondary_norad_id", chinese_secondary.group(2).strip())

    norad_pairs = re.findall(
        r"NORAD编号为(\d+)的(?:空间碎片|碎片|测试卫星|卫星|目标)?([A-Z][A-Z0-9-]+)",
        dense,
    )
    if norad_pairs:
        cdm["primary_norad_id"] = norad_pairs[0][0]
        cdm.setdefault("primary_object_name", norad_pairs[0][1])
    if len(norad_pairs) >= 2:
        cdm["secondary_norad_id"] = norad_pairs[1][0]
        cdm.setdefault("secondary_object_name", norad_pairs[1][1])

    tca = _parse_chinese_utc_time(dense)
    if tca:
        cdm["tca_utc"] = tca

    distance_match = re.search(r"(?:最近距离|最近接近距离|最小距离)[^0-9]*(\d+(?:\.\d+)?)(米|m|km|公里)", dense, re.I)
    if not distance_match:
        distance_match = re.search(r"MISS_DISTANCE\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(m|km)", compact, re.I)
    if distance_match:
        value = float(distance_match.group(1))
        unit = distance_match.group(2).lower()
        cdm["miss_distance_m"] = round(value * 1000, 3) if unit in {"km", "公里"} else value

    speed_match = re.search(r"相对速度[^0-9]*(\d+(?:\.\d+)?)(米/秒|m/s|km/s)", dense, re.I)
    if not speed_match:
        speed_match = re.search(r"RELATIVE_SPEED\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(m/s|km/s)", compact, re.I)
    if speed_match:
        speed = float(speed_match.group(1))
        unit = speed_match.group(2).lower()
        cdm["relative_speed_mps"] = round(speed * 1000, 3) if unit == "km/s" else speed

    probability = _first_match(dense, r"碰撞概率[^0-9]*(\d+(?:\.\d+)?(?:e[+-]?\d+)?)")
    if not probability:
        probability = _first_match(compact, r"COLLISION_PROBABILITY\s*[:=]?\s*(\d+(?:\.\d+)?(?:e[+-]?\d+)?)")
    if probability:
        cdm["collision_probability"] = float(probability)

    reference_frame = _first_match(dense, r"采用([A-Z0-9/_-]+)相对?坐标?参考系")
    if not reference_frame:
        reference_frame = _first_match(dense, r"参考系[^A-Z0-9]*([A-Z0-9/_-]+)")
    if not reference_frame:
        reference_frame = _first_match(compact, r"RELATIVE_REFERENCE_FRAME\s*[:=]?\s*([A-Z0-9/_-]+)")
    if reference_frame:
        cdm["reference_frame"] = reference_frame

    if "协方差" in dense or "COVARIANCE" in compact.upper():
        cdm["covariance_present"] = "不包含协方差" not in dense and "无协方差" not in dense

    tle_sets = _extract_tle_sets(text, source=source)
    if tle_sets:
        cdm["tle_sets"] = tle_sets

    return cdm


def _read_text_input_file(item: dict[str, Any]) -> tuple[str, str] | None:
    file_type = str(item.get("file_type") or "").lower()
    if file_type not in {".txt", ".md", ".tle"}:
        return None
    stored_path = item.get("stored_path") or ""
    path = Path(stored_path)
    if not stored_path or not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    if not text.strip():
        return None
    return item.get("original_name") or path.name or "text-input", text


def _read_pdf_text_input_file(item: dict[str, Any]) -> tuple[str, str] | None:
    file_type = str(item.get("file_type") or "").lower()
    stored_path = item.get("stored_path") or ""
    path = Path(stored_path)
    if file_type != ".pdf" or not stored_path or not path.exists():
        return None
    try:
        from pdfminer.high_level import extract_text
    except Exception:
        return None
    try:
        text = extract_text(str(path))
    except Exception:
        return None
    if not text.strip():
        return None
    return item.get("original_name") or path.name or "pdf-input", text


def _extract_tles_from_input_files(input_files: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for item in input_files:
        loaded = _read_text_input_file(item)
        if not loaded:
            continue
        source, text = loaded
        merged.update(_extract_tle_sets(text, source=source))
    return merged


def _extract_tle_sets(text: str, *, source: str = "text-input") -> dict[str, dict[str, str]]:
    lines = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    tle_sets: dict[str, dict[str, str]] = {}
    line1_re = re.compile(r"^1\s+(\d{5})[A-Z]?\s+.+")
    line2_re = re.compile(r"^2\s+(\d{5})\s+.+")
    for index, line in enumerate(lines):
        line1_match = line1_re.match(line)
        if not line1_match or index + 1 >= len(lines):
            continue
        next_line = lines[index + 1].strip()
        line2_match = line2_re.match(next_line)
        if not line2_match or line2_match.group(1) != line1_match.group(1):
            continue
        norad_id = line1_match.group(1)
        object_name = None
        if index > 0:
            candidate = lines[index - 1].strip()
            if candidate and not candidate.startswith(("1 ", "2 ")) and len(candidate) <= 80:
                object_name = candidate
        tle_sets[norad_id] = {
            "line1": line,
            "line2": next_line,
            "source": source,
        }
        if object_name:
            tle_sets[norad_id]["object_name"] = object_name
    return tle_sets


def _extract_cdm_with_llm(text: str) -> dict[str, Any] | None:
    messages = [
        {"role": "system", "content": CDM_EXTRACTION_SYSTEM_PROMPT},
        {"role": "user", "content": CDM_EXTRACTION_USER_PROMPT.format(text=text[:6000])},
    ]
    try:
        result = _chat_completion_json(messages)
    except Exception:
        return None
    return result if isinstance(result, dict) else None


def _chat_completion_json(messages: list[dict[str, str]]) -> dict[str, Any] | None:
    if not settings.OPENAI_API_KEY:
        return None
    import httpx

    payload: dict[str, Any] = {
        "model": settings.OPENAI_MODEL,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": settings.OPENAI_MAX_TOKENS,
        "stream": False,
        "response_format": {"type": "json_object"},
    }
    if settings.OPENAI_REASONING_EFFORT:
        payload["reasoning_effort"] = settings.OPENAI_REASONING_EFFORT

    response = httpx.post(
        f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=settings.OPENAI_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    data = response.json()
    choices = data.get("choices") or []
    if not choices:
        return None
    content = ((choices[0].get("message") or {}).get("content") or "").strip()
    if content.startswith("```json"):
        content = content.replace("```json", "", 1).strip()
    elif content.startswith("```"):
        content = content.replace("```", "", 1).strip()
    if content.endswith("```"):
        content = content.rsplit("```", 1)[0].strip()
    return json.loads(content)


def _compact_cdm_text(text: str) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"NOR\s+AD", "NORAD", compact, flags=re.I)


def _dense_cdm_text(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _first_match(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text, re.I)
    return match.group(1) if match else None


def _parse_chinese_utc_time(text: str) -> str | None:
    match = re.search(
        r"(\d{4})年(\d{1,2})月(\d{1,2})日(\d{1,2})时(\d{1,2})分(\d{1,2})秒UTC",
        text,
    )
    if match:
        year, month, day, hour, minute, second = [int(part) for part in match.groups()]
        return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}:{second:02d}Z"
    iso = _first_match(text, r"TCA[:：]?\s*(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)")
    if iso:
        return iso
    iso = _first_match(text, r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)")
    return iso


def _rule_based_recommendation(fields: list[dict[str, Any]], skill: CollisionWarningSkill | None = None) -> dict[str, Any]:
    skill = skill or load_collision_warning_skill()
    thresholds = skill.risk_thresholds
    probability_item = _field_item(fields, "碰撞概率", skill)
    distance_item = _field_item(fields, "最小距离", skill)
    probability = _as_float(probability_item.get("value") if probability_item else None)
    distance_m = _distance_to_meters(
        distance_item.get("value") if distance_item else None,
        distance_item.get("unit") if distance_item else None,
    )

    matched_rules = []
    high_probability = probability is not None and probability >= thresholds.high_probability
    warning_probability = probability is not None and probability >= thresholds.warning_probability
    close_distance = distance_m is not None and distance_m <= thresholds.close_distance_m
    warning_distance = distance_m is not None and distance_m <= thresholds.warning_distance_m

    if high_probability:
        rule = skill.rule("R-001")
        matched_rules.append(
            {
                "rule_id": "R-001",
                "rule_name": rule.get("rule_name", "高概率阈值规则"),
                "condition": rule.get("condition", "Pc >= high_probability"),
                "threshold": _format_probability(thresholds.high_probability),
                "actual": _format_probability(probability),
            }
        )
    elif warning_probability:
        rule = skill.rule("R-002")
        matched_rules.append(
            {
                "rule_id": "R-002",
                "rule_name": rule.get("rule_name", "概率预警规则"),
                "condition": rule.get("condition", "Pc >= warning_probability"),
                "threshold": _format_probability(thresholds.warning_probability),
                "actual": _format_probability(probability),
            }
        )
    if close_distance:
        rule = skill.rule("R-003")
        matched_rules.append(
            {
                "rule_id": "R-003",
                "rule_name": rule.get("rule_name", "近距离接近规则"),
                "condition": rule.get("condition", "D <= close_distance_m"),
                "threshold": _format_distance(thresholds.close_distance_m),
                "actual": _format_distance(distance_m),
            }
        )
    elif warning_distance:
        rule = skill.rule("R-004")
        matched_rules.append(
            {
                "rule_id": "R-004",
                "rule_name": rule.get("rule_name", "安全包络预警规则"),
                "condition": rule.get("condition", "D <= warning_distance_m"),
                "threshold": _format_distance(thresholds.warning_distance_m),
                "actual": _format_distance(distance_m),
            }
        )

    if high_probability or close_distance:
        recommendation_type = "immediate_evade"
        confidence = 0.9
        action = "建议立即执行规避机动"
    elif warning_probability or warning_distance:
        recommendation_type = "orbit_maintain"
        confidence = 0.78
        action = "建议进行轨道维持评估并加强观测"
    elif probability is None or distance_m is None:
        recommendation_type = "data_insufficient"
        confidence = 0.45
        action = "缺少碰撞概率或最小距离，当前只能给出数据不足结论，请补充关键风险字段后再进行处置判断"
    else:
        recommendation_type = "continue_observe"
        confidence = 0.82
        action = "建议继续观测"

    reasoning = (
        f"碰撞概率 {_format_probability(probability)}，最小距离 {_format_distance(distance_m)}。"
        f"{action}。"
    )
    return {
        "recommendation_type": recommendation_type,
        "confidence": confidence,
        "reasoning": reasoning,
        "matched_rules": matched_rules,
        "multi_agent_eval": None,
        "manual_review_required": False,
        "manual_review_reason": None,
    }


def _fields_with_cdm_clean_fallback(fields: list[dict[str, Any]], cdm_clean: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not cdm_clean:
        return fields

    merged = list(fields)
    present = {str(field.get("name")) for field in merged}
    present_canonical = {FIELD_ALIASES.get(name, name) for name in present}
    for field in _cdm_clean_to_fields(cdm_clean):
        name = str(field.get("name"))
        canonical = FIELD_ALIASES.get(name, name)
        if name not in present and canonical not in present_canonical:
            merged.append(field)
            present.add(name)
            present_canonical.add(canonical)
    return merged


def _reconcile_plugin_physics(recommendation: dict[str, Any], skill: CollisionWarningSkill | None = None) -> dict[str, Any]:
    skill = skill or load_collision_warning_skill()
    physics_check = recommendation.get("plugin_physics_check") or {}
    if physics_check.get("status") != "conflict":
        return recommendation

    reconciled = dict(recommendation)
    original_reasoning = reconciled.get("reasoning") or ""
    distance_delta = physics_check.get("distance_delta_m")
    tca_delta = physics_check.get("tca_delta_seconds")
    conflict_rule = {
        "rule_id": "R-PHY-001",
        "rule_name": skill.rule("R-PHY-001").get("rule_name", "物理校验一致性规则"),
        "condition": "可扩展校验 Harness 检测到轨道/观测数据与外部 CDM 差异超过阈值",
        "threshold": (
            f"距离倍率 >= {skill.risk_thresholds.physics_distance_ratio:g} "
            f"或 TCA 差异 >= {skill.risk_thresholds.physics_tca_delta_seconds:g}s"
        ),
        "actual": f"距离差 {distance_delta} m，TCA差 {tca_delta} s",
    }
    matched_rules = list(reconciled.get("matched_rules") or [])
    if not any(rule.get("rule_id") == conflict_rule["rule_id"] for rule in matched_rules):
        matched_rules.append(conflict_rule)

    reconciled.update(
        {
            "recommendation_type": "data_conflict_review",
            "confidence": min(float(reconciled.get("confidence") or 0.6), 0.6),
            "matched_rules": matched_rules,
            "manual_review_required": False,
            "manual_review_reason": None,
            "reasoning": (
                f"{original_reasoning} 物理校验与外部 CDM 差异显著："
                f"{physics_check.get('message')} 最终结论调整为数据冲突，"
                "不输出自动规避或继续观测的单一处置指令；请复核 CDM、TLE/星历来源和计算模型。"
            ).strip(),
        }
    )
    return reconciled


def _plugin_status_label(status: str | None) -> str:
    return PLUGIN_STATUS_LABELS.get(status or "", status or "未知状态")


def _plugin_error_hint(error: str | None) -> str:
    if not error:
        return ""
    if "connect" in error.lower() or "connection" in error.lower():
        return "连接失败或服务未启动，"
    if "timeout" in error.lower():
        return "调用超时，"
    return f"错误信息：{error}，"


def _harness_run(harness_report: dict[str, Any], check_id: str) -> dict[str, Any]:
    for run in harness_report.get("runs") or []:
        if run.get("check_id") == check_id:
            return run
    return {}


def _cdm_clean_to_fields(cdm: dict[str, Any]) -> list[dict[str, Any]]:
    cdm = _normalize_cdm_clean(cdm)
    labels = {
        "message_id": ("事件编号", ""),
        "conjunction_id": ("交会事件编号", ""),
        "primary_object_name": ("目标标识", ""),
        "secondary_object_name": ("碰撞对象", ""),
        "primary_norad_id": ("主目标 NORAD", ""),
        "secondary_norad_id": ("副目标 NORAD", ""),
        "tca_utc": ("最近接近时间", ""),
        "miss_distance_m": ("最小距离", "m"),
        "relative_speed_mps": ("相对速度", "m/s"),
        "collision_probability": ("碰撞概率", ""),
        "reference_frame": ("参考坐标系", ""),
        "covariance_present": ("协方差信息", ""),
    }
    evidence_source = cdm.get("_evidence_source") or "cdm-app"
    fields = []
    for key, (name, unit) in labels.items():
        if key not in cdm:
            continue
        fields.append(
            {
                "name": name,
                "value": cdm.get(key),
                "unit": unit,
                "confidence": 0.95,
                "evidence": {
                    "source": evidence_source,
                    "page": 1,
                    "paragraph": 0,
                    "text": key,
                },
            }
        )
    return fields


def _missing_cdm_key_fields(cdm: dict[str, Any], skill: CollisionWarningSkill | None = None) -> list[str]:
    cdm = _normalize_cdm_clean(cdm)
    skill = skill or load_collision_warning_skill()
    required = skill.required_cdm_keys or [
        "primary_object_name",
        "secondary_object_name",
        "tca_utc",
        "miss_distance_m",
        "collision_probability",
    ]
    return [field for field in required if cdm.get(field) in (None, "")]
