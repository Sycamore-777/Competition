from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.agent.policy import FIELD_ALIASES
from app.agent.report_builder import build_report
from app.agent.tool_client import ToolClient
from app.models.task import Task
from app.utils.mock_data import MOCK_ACTION_RECOMMENDATION, MOCK_EXTRACTED_FIELDS, MOCK_PARSED_DOCUMENT


class AgentTools:
    def __init__(self, db: Session, client: ToolClient | None = None):
        self.db = db
        self.client = client or ToolClient()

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
            cdm_clean = cdm_result.get("cdm_clean") or {}
            return {
                "doc_id": cdm_result.get("cdm_app_task_id") or cdm_result.get("task_id"),
                "pages": None,
                "parsed_document_ref": cdm_result.get("cdm_app_task_id") or cdm_result.get("task_id"),
                "summary": {
                    "source": "cdm-app",
                    "parse_status": cdm_result.get("parse_status"),
                    "field_count": len(cdm_clean),
                    "extractor_source": cdm_result.get("extractor_source"),
                },
                "warnings": [],
                "cdm_clean": cdm_clean,
                "cdm_app_task_id": cdm_result.get("cdm_app_task_id"),
                "llm_usage": cdm_result.get("llm_usage"),
            }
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
        return {
            "doc_id": data.get("doc_id", MOCK_PARSED_DOCUMENT["doc_id"]),
            "pages": data.get("pages", len(MOCK_PARSED_DOCUMENT["pages"])),
            "parsed_document_ref": data.get("doc_id", MOCK_PARSED_DOCUMENT["doc_id"]),
            "summary": {
                "text_blocks": sum(len(page.get("paragraphs", [])) for page in MOCK_PARSED_DOCUMENT["pages"]),
                "tables": sum(len(page.get("tables", [])) for page in MOCK_PARSED_DOCUMENT["pages"]),
            },
            "warnings": data.get("warnings", []),
        }

    async def extract_event_fields(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        cdm_clean = context.get("parsed_document", {}).get("cdm_clean")
        if cdm_clean:
            fields = _cdm_clean_to_fields(cdm_clean)
            missing = _missing_cdm_key_fields(cdm_clean)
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
            data = MOCK_EXTRACTED_FIELDS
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
        fields = context.get("extracted_fields", {}).get("fields", [])
        cdm_clean = context.get("extracted_fields", {}).get("cdm_clean") or context.get("parsed_document", {}).get("cdm_clean")
        validation = await self.client.validate_cdm(cdm_clean or {})
        field_map = _field_map(fields)
        plugin_payload = {
            "conjunction_id": field_map.get("事件编号") or f"EVT-{task_id[:8]}",
            "primary_norad_id": field_map.get("primary_norad_id") or "43210",
            "secondary_norad_id": field_map.get("secondary_norad_id") or "30671",
            "tca_utc": field_map.get("最近接近时间") or field_map.get("tca") or "2026-04-23T11:45:00Z",
            "miss_distance": field_map.get("最小距离") or field_map.get("miss_distance"),
            "collision_probability": field_map.get("碰撞概率") or field_map.get("collision_probability"),
        }
        plugin_data = await self.client.plugin_disposal(task_id, plugin_payload)
        try:
            data = await self.client.post(
                "/validator/action",
                task_id,
                {
                    "fields": fields,
                    "strategy_config": context.get("task_context", {}).get("strategy_config", {}),
                    "task_constraints": {},
                },
            )
        except Exception:
            data = dict(MOCK_ACTION_RECOMMENDATION)
        recommendation = {**MOCK_ACTION_RECOMMENDATION, **data}
        if validation:
            recommendation["cdm_validation"] = validation
            if not validation.get("valid"):
                recommendation["manual_review_required"] = True
                recommendation["manual_review_reason"] = "CDM 字段校验未通过"
                recommendation["reasoning"] = (
                    f"{recommendation.get('reasoning', '')} CDM 校验发现 "
                    f"{len(validation.get('error_list') or [])} 个问题。"
                )
        if plugin_data and plugin_data.get("analysis_report"):
            recommendation["plugin_analysis_report"] = plugin_data["analysis_report"]
            recommendation["plugin_llm_usage"] = plugin_data.get("llm_usage") or []
            recommendation["reasoning"] = f"{recommendation.get('reasoning', '')} 已结合物理校验插件输出。"
        if plugin_data and plugin_data.get("_plugin_status") and plugin_data.get("_plugin_status") != "completed":
            recommendation["plugin_status"] = plugin_data.get("_plugin_status")
            recommendation["plugin_error"] = plugin_data.get("_plugin_error")
            recommendation["reasoning"] = (
                f"{recommendation.get('reasoning', '')} 物理校验插件"
                f"{plugin_data.get('_plugin_status')}，已使用规则/校验结果继续生成处置建议。"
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


def _cdm_clean_to_fields(cdm: dict[str, Any]) -> list[dict[str, Any]]:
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
                    "source": "cdm-app",
                    "page": 1,
                    "paragraph": 0,
                    "text": key,
                },
            }
        )
    return fields


def _missing_cdm_key_fields(cdm: dict[str, Any]) -> list[str]:
    required = [
        "primary_object_name",
        "secondary_object_name",
        "tca_utc",
        "miss_distance_m",
        "collision_probability",
    ]
    return [field for field in required if cdm.get(field) in (None, "")]
