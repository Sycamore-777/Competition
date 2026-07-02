import json
import os
import sys
from pathlib import Path
from typing import Optional

sys.path.append(str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1]))

from config_loader import load_project_env
from prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE

load_project_env()


def _load_config() -> dict:
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

    llm_cfg = config.get("llm", {})

    return {
        "model": _env_first("CDM_LLM_MODEL", "OPENAI_MODEL", default=llm_cfg.get("model", "Qwen/Qwen3-8B")),
        "api_key": _env_first(
            "OPENAI_API_KEY",
            default=llm_cfg.get("api_key", ""),
        ),
        "base_url": _env_first(
            "CDM_LLM_BASE_URL",
            "OPENAI_BASE_URL",
            default=llm_cfg.get("base_url", "https://api.siliconflow.cn/v1"),
        ),
        "temperature": float(_env_first("CDM_LLM_TEMPERATURE", default=llm_cfg.get("temperature", 0.0))),
        "max_tokens": int(_env_first("CDM_LLM_MAX_TOKENS", default=llm_cfg.get("max_tokens", 1024))),
    }


def _env_first(*env_keys: str, default):
    for env_key in env_keys:
        val = os.environ.get(env_key)
        if val not in (None, ""):
            return val
    return default


_CFG = _load_config()

def set_llm_config(**kwargs):
    """运行时覆盖 LLM 配置。"""
    _CFG.update(kwargs)


def get_llm_config() -> dict:
    return dict(_CFG)


def _usage_to_dict(usage) -> dict:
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


def _call_llm(messages: list[dict]) -> tuple[str, dict]:
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError(
            "openai 未安装。请执行: pip install openai"
        )

    client = OpenAI(
        api_key=_CFG["api_key"],
        base_url=_CFG["base_url"],
    )

    resp = client.chat.completions.create(
        model=_CFG["model"],
        messages=messages,
        temperature=_CFG["temperature"],
        max_tokens=_CFG["max_tokens"],
    )
    return resp.choices[0].message.content, {
        "model": getattr(resp, "model", None) or _CFG["model"],
        "usage": _usage_to_dict(getattr(resp, "usage", None)),
    }


def _parse_llm_output(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        for prefix in ("```json", "```JSON", "```"):
            if raw.startswith(prefix):
                raw = raw[len(prefix):]
                if raw.endswith("```"):
                    raw = raw[:-3]
                break

    return json.loads(raw)


def extract_with_llm(text: str) -> Optional[dict]:
    """用 LLM 从文本中抽取 CDM 字段，失败返回 None。"""
    if not _CFG["api_key"]:
        return None

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_PROMPT_TEMPLATE.format(text=text[:4000])},
    ]

    try:
        raw, _meta = _call_llm(messages)
        data = _parse_llm_output(raw)
        return data
    except Exception:
        return None


def extract_with_llm_with_meta(text: str) -> Optional[dict]:
    """用 LLM 抽取 CDM 字段，并返回 provider 精确 token usage。"""
    if not _CFG["api_key"]:
        return None

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_PROMPT_TEMPLATE.format(text=text[:4000])},
    ]

    try:
        raw, meta = _call_llm(messages)
        data = _parse_llm_output(raw)
        return {
            "cdm_clean": data,
            "llm_usage": {
                "provider": "openai_compatible",
                "model": meta.get("model") or _CFG["model"],
                **(meta.get("usage") or {}),
            },
            "llm_messages": {
                "system_chars": len(SYSTEM_PROMPT),
                "user_chars": len(messages[1]["content"]),
            },
        }
    except Exception:
        return None
