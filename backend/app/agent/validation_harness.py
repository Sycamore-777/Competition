from __future__ import annotations

from typing import Any

from app.agent.domain_skill import CollisionWarningSkill


class ValidationHarness:
    def __init__(self, client: Any, skill: CollisionWarningSkill):
        self.client = client
        self.skill = skill

    async def run(self, task_id: str, cdm_clean: dict[str, Any] | None, fields: list[dict[str, Any]]) -> dict[str, Any]:
        cdm = cdm_clean or {}
        runs: list[dict[str, Any]] = []
        for check in self.skill.harness_checks:
            check_type = check.get("type")
            if check_type == "cdm_app_validate":
                runs.append(await self._run_cdm_schema(cdm, check))
            elif check_type == "plugin_disposal":
                runs.append(await self._run_sgp4(task_id, cdm, fields, check))
            else:
                runs.append(
                    {
                        "check_id": check.get("id", "unknown"),
                        "name": check.get("name", "未命名校验"),
                        "type": check_type,
                        "status": "not_supported",
                        "message": "当前版本尚未实现该校验类型。",
                    }
                )
        return {
            "skill_profile": self.skill.summary(),
            "runs": runs,
            "summary": _summarize_runs(runs),
        }

    async def _run_cdm_schema(self, cdm_clean: dict[str, Any], check: dict[str, Any]) -> dict[str, Any]:
        try:
            output = await self.client.validate_cdm(cdm_clean)
        except Exception as exc:
            return _run(
                check,
                status="failed",
                message=f"CDM schema 校验调用失败: {exc}",
            )
        if output is None:
            return _run(check, status="skipped", message="CDM schema 校验服务未返回结果。")
        status = "passed" if output.get("valid") else "warning"
        return _run(
            check,
            status=status,
            message=output.get("message") or ("通过" if status == "passed" else "存在字段问题"),
            output=output,
        )

    async def _run_sgp4(
        self,
        task_id: str,
        cdm_clean: dict[str, Any],
        fields: list[dict[str, Any]],
        check: dict[str, Any],
    ) -> dict[str, Any]:
        payload = _build_disposal_payload(task_id, cdm_clean, fields)
        missing = [
            key
            for key in ("primary_norad_id", "secondary_norad_id", "tca_utc")
            if not payload.get(key)
        ]
        if not payload.get("tles"):
            missing.append("tles")
        if missing:
            if missing == ["tles"]:
                message = "用户未提供完整 TLE，未执行 SGP4 物理校验。"
            else:
                message = "缺少 NORAD 编号、TCA 或 TLE，跳过 SGP4 物理校验。"
            return _run(
                check,
                status="skipped",
                message=message,
                details={"missing": missing},
            )
        try:
            output = await self.client.plugin_disposal(task_id, payload)
        except Exception as exc:
            return _run(check, status="failed", message=f"SGP4 校验调用失败: {exc}", details={"payload": payload})
        if not output:
            return _run(check, status="skipped", message="SGP4 插件未返回结果。", details={"payload": payload})
        plugin_status = output.get("_plugin_status")
        if plugin_status and plugin_status != "completed":
            return _run(
                check,
                status=plugin_status,
                message=output.get("_plugin_error") or "SGP4 插件未完成。",
                output=output,
                details={"payload": payload},
            )
        physics = output.get("physics_check") or {}
        status = physics.get("status") or "completed"
        return _run(
            check,
            status=status,
            message=physics.get("message") or "SGP4 物理校验已完成。",
            output=output,
            details={"payload": payload},
        )


def _run(
    check: dict[str, Any],
    *,
    status: str,
    message: str,
    output: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = {
        "check_id": check.get("id"),
        "name": check.get("name"),
        "type": check.get("type"),
        "status": status,
        "message": message,
    }
    if output is not None:
        data["output"] = output
    if details:
        data["details"] = details
    return data


def _summarize_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    statuses = [str(run.get("status") or "") for run in runs]
    if "conflict" in statuses:
        overall = "conflict"
    elif any(status in {"failed", "unavailable", "timeout"} for status in statuses):
        overall = "degraded"
    elif any(status in {"warning", "insufficient_data", "skipped"} for status in statuses):
        overall = "partial"
    else:
        overall = "passed"
    return {
        "overall_status": overall,
        "executed_checks": len([status for status in statuses if status not in {"skipped", "not_supported"}]),
        "total_checks": len(runs),
        "conflict_checks": [run.get("check_id") for run in runs if run.get("status") == "conflict"],
    }


def _build_disposal_payload(task_id: str, cdm_clean: dict[str, Any], fields: list[dict[str, Any]]) -> dict[str, Any]:
    field_map = {str(field.get("name")): field.get("value") for field in fields}
    distance_item = _field_item(fields, "最小距离")
    payload = {
        "conjunction_id": (
            field_map.get("事件编号")
            or field_map.get("交会事件编号")
            or cdm_clean.get("message_id")
            or cdm_clean.get("conjunction_id")
            or f"EVT-{task_id[:8]}"
        ),
        "primary_norad_id": field_map.get("主目标 NORAD") or field_map.get("primary_norad_id") or cdm_clean.get("primary_norad_id"),
        "secondary_norad_id": field_map.get("副目标 NORAD") or field_map.get("secondary_norad_id") or cdm_clean.get("secondary_norad_id"),
        "tca_utc": field_map.get("最近接近时间") or field_map.get("tca") or cdm_clean.get("tca_utc"),
        "miss_distance": field_map.get("最小距离") or field_map.get("miss_distance") or cdm_clean.get("miss_distance_m"),
        "miss_distance_unit": distance_item.get("unit") if distance_item else "m",
        "collision_probability": field_map.get("碰撞概率") or field_map.get("collision_probability") or cdm_clean.get("collision_probability"),
    }
    if cdm_clean.get("tle_sets"):
        payload["tles"] = cdm_clean.get("tle_sets")
    return payload


def _field_item(fields: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    for field in fields:
        if str(field.get("name")) == name:
            return field
    return None
