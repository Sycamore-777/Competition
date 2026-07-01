from __future__ import annotations

import os
from typing import Any

import httpx

from app.config import settings


class UpstreamError(Exception):
    """Base for all upstream failures. Retryable by default."""

    def __init__(self, step: str, message: str):
        super().__init__(f"[{step}] {message}")
        self.step = step
        self.message = message


class UpstreamTimeout(UpstreamError):
    pass


class UpstreamHTTPError(UpstreamError):
    def __init__(self, step: str, status: int, body: str):
        super().__init__(step, f"HTTP {status}: {body[:200]}")
        self.status = status


class UpstreamBusinessError(UpstreamError):
    def __init__(self, step: str, code: int, message: str):
        super().__init__(step, f"code={code} message={message}")
        self.code = code


class NodeFailed(Exception):
    """Raised when retries are exhausted. Stops the graph."""

    def __init__(self, step: str, cause: Exception):
        super().__init__(f"[{step}] permanently failed: {cause}")
        self.step = step
        self.cause = cause


def _base_url() -> str:
    return os.getenv("INTERNAL_API_BASE_URL", settings.INTERNAL_API_BASE_URL)


def _timeout() -> float:
    return float(os.getenv("INTERNAL_API_TIMEOUT", "10"))


def _headers() -> dict[str, str]:
    if not settings.API_KEY:
        return {}
    return {"X-API-Key": settings.API_KEY}


# FAIL_ONCE=true 让每个节点第一次调用必抛 500，用来人肉验证重试路径。
_fail_once_fired: set[str] = set()


def _maybe_fail_once(step: str) -> None:
    if os.getenv("FAIL_ONCE", "").lower() not in {"1", "true", "yes"}:
        return
    if step in _fail_once_fired:
        return
    _fail_once_fired.add(step)
    raise UpstreamHTTPError(step, 500, "FAIL_ONCE injected failure")


async def call_internal(
    method: str,
    path: str,
    step: str,
    *,
    json: dict[str, Any] | None = None,
) -> Any:
    """Call backend internal API. Returns APIResponse.data on success."""
    _maybe_fail_once(step)

    url = f"{_base_url().rstrip('/')}{path}"
    try:
        async with httpx.AsyncClient(timeout=_timeout()) as client:
            resp = await client.request(method, url, json=json, headers=_headers())
    except httpx.TimeoutException as exc:
        raise UpstreamTimeout(step, f"timeout calling {method} {path}") from exc
    except httpx.RequestError as exc:
        raise UpstreamHTTPError(step, 0, f"request error: {exc}") from exc

    if resp.status_code >= 400:
        raise UpstreamHTTPError(step, resp.status_code, resp.text)

    try:
        payload = resp.json()
    except ValueError as exc:
        raise UpstreamBusinessError(step, -1, f"invalid JSON: {exc}") from exc

    code = payload.get("code", 200)
    if code != 200:
        raise UpstreamBusinessError(step, code, payload.get("message", ""))

    return payload.get("data")
