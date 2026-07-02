from __future__ import annotations

from typing import Any
from uuid import uuid4
import asyncio
from pathlib import Path

import httpx

from app.config import settings
from app.utils.logger import logger


class ToolClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or settings.COLLAB_API_BASE_URL).rstrip("/")
        self.cdm_app_base_url = settings.CDM_APP_BASE_URL.rstrip("/") if settings.CDM_APP_BASE_URL else None

    async def post(self, path: str, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        envelope = {"task_id": task_id, "log_id": f"log_{uuid4().hex[:12]}", "input": payload}
        url = f"{self.base_url}{path}"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(url, json=envelope, headers={"X-API-Key": settings.API_KEY})
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            logger.warning("[agent] tool client post failed: {} {}", url, exc)
            raise
        return self._unwrap(data)

    async def plugin_disposal(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        if not settings.DISPOSAL_PLUGIN_BASE_URL:
            return None
        url = f"{settings.DISPOSAL_PLUGIN_BASE_URL.rstrip('/')}/api/v1/plugin/disposal"
        envelope = {"task_id": task_id, "log_id": f"log_{uuid4().hex[:12]}", "input": payload}
        try:
            async with httpx.AsyncClient(timeout=settings.DISPOSAL_PLUGIN_TIMEOUT_SECONDS) as client:
                response = await client.post(url, json=envelope)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            logger.warning(
                "[agent] disposal plugin timeout after {}s: {}",
                settings.DISPOSAL_PLUGIN_TIMEOUT_SECONDS,
                exc,
            )
            return {
                "_plugin_status": "timeout",
                "_plugin_error": f"timeout after {settings.DISPOSAL_PLUGIN_TIMEOUT_SECONDS}s",
            }
        except Exception as exc:
            logger.warning("[agent] disposal plugin unavailable: {}", exc)
            return {"_plugin_status": "unavailable", "_plugin_error": str(exc)}

        if data.get("code") != 200:
            logger.warning("[agent] disposal plugin returned non-200: {}", data.get("message"))
            return {
                "_plugin_status": "failed",
                "_plugin_error": data.get("message") or f"code={data.get('code')}",
            }
        result = data.get("data") or {}
        result["_plugin_status"] = "completed"
        return result

    async def parse_cdm_pdf(self, file_path: str) -> dict[str, Any] | None:
        if not self.cdm_app_base_url:
            return None
        path = Path(file_path)
        if not path.exists() or path.suffix.lower() != ".pdf":
            return None

        upload_url = f"{self.cdm_app_base_url}/api/v1/cdm/upload"
        query_url = f"{self.cdm_app_base_url}/api/v1/cdm/query"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                with path.open("rb") as f:
                    upload = await client.post(
                        upload_url,
                        files={"file": (path.name, f, "application/pdf")},
                    )
                upload.raise_for_status()
                upload_data = upload.json()
        except Exception as exc:
            logger.warning("[agent] cdm-app upload unavailable: {}", exc)
            return None

        if upload_data.get("code") != 0:
            logger.warning("[agent] cdm-app upload failed: {}", upload_data)
            return None

        cdm_task_id = (upload_data.get("data") or {}).get("task_id")
        if not cdm_task_id:
            return None

        deadline = asyncio.get_running_loop().time() + settings.CDM_APP_TIMEOUT_SECONDS
        while asyncio.get_running_loop().time() < deadline:
            try:
                async with httpx.AsyncClient(timeout=settings.CDM_APP_QUERY_TIMEOUT_SECONDS) as client:
                    response = await client.get(query_url, params={"task_id": cdm_task_id})
                data = response.json()
            except Exception as exc:
                logger.warning("[agent] cdm-app query failed: {}", exc)
                return None

            code = data.get("code")
            if code == 0:
                result = data.get("data") or {}
                result["cdm_app_task_id"] = cdm_task_id
                return result
            if code == 2002:
                await asyncio.sleep(settings.CDM_APP_POLL_INTERVAL_SECONDS)
                continue
            logger.warning("[agent] cdm-app parse failed: {}", data)
            return None

        logger.warning("[agent] cdm-app parse timeout task_id={}", cdm_task_id)
        return None

    async def validate_cdm(self, cdm_clean: dict[str, Any]) -> dict[str, Any] | None:
        if not self.cdm_app_base_url or not cdm_clean:
            return None
        url = f"{self.cdm_app_base_url}/api/v1/cdm/validate"
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                response = await client.post(url, json={"cdm_clean": cdm_clean})
            data = response.json()
        except Exception as exc:
            logger.warning("[agent] cdm-app validate unavailable: {}", exc)
            return None
        return {
            "valid": data.get("code") == 0,
            "message": data.get("msg"),
            "error_list": (data.get("data") or {}).get("error_list", []),
            "raw": data,
        }

    def _unwrap(self, data: dict[str, Any]) -> dict[str, Any]:
        code = data.get("code", 200)
        if code != 200:
            raise RuntimeError(data.get("message") or f"tool API returned {code}")
        return data.get("data") or {}
