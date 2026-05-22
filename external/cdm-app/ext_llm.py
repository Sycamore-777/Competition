import json
import os
from pathlib import Path
from typing import Optional


def _load_config() -> dict:
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)

    llm_cfg = config.get("llm", {})

    return {
        "model": _env_first("CDM_LLM_MODEL", llm_cfg.get("model", "deepseek-v4-flash")),
        "api_key": _env_first("CDM_LLM_API_KEY", llm_cfg.get("api_key", "")),
        "base_url": _env_first("CDM_LLM_BASE_URL", llm_cfg.get("base_url", "https://api.deepseek.com/v1")),
        "temperature": float(_env_first("CDM_LLM_TEMPERATURE", llm_cfg.get("temperature", 0.0))),
        "max_tokens": int(_env_first("CDM_LLM_MAX_TOKENS", llm_cfg.get("max_tokens", 1024))),
    }


def _env_first(env_key: str, default):
    val = os.environ.get(env_key)
    if val is not None:
        return val
    if env_key == "CDM_LLM_API_KEY" and not val:
        dk = os.environ.get("DEEPSEEK_API_KEY")
        if dk:
            return dk
    return default


_CFG = _load_config()

SYSTEM_PROMPT = """你是一个航天领域 CDM (Conjunction Data Message) 数据抽取引擎。我会给你一段交会预警的中文或英文文本，你需要从中精确提取以下 12 个字段并以 JSON 格式返回。

字段规范：
- message_id: CDM 消息编号，格式 CDM-YYYYMMDD-NNN（如 CDM-20260422-001）
- conjunction_id: 交会事件编号，格式 CONJ-YYYYMMDD-NNN（如 CONJ-20260422-001）
- primary_object_name: 主目标物体名称（字符串）
- secondary_object_name: 副目标物体名称（字符串）
- primary_norad_id: 主目标 NORAD 编号（5 位数字字符串）
- secondary_norad_id: 副目标 NORAD 编号（5 位数字字符串）
- tca_utc: 最近接近时刻，ISO 8601 格式 YYYY-MM-DDTHH:MM:SSZ（中文日期需转换）
- miss_distance_m: 最近距离，单位为米，数值类型
- relative_speed_mps: 相对速度，单位为米/秒（m/s），数值类型
- collision_probability: 碰撞概率，数值类型
- reference_frame: 参考坐标系，大写字符串（如 RTN、RIN、RIC 等）
- covariance_present: 是否包含协方差信息，布尔值

规则：
1. 只输出一个合法的 JSON 对象，不要有任何额外文字、注释或 markdown 标记。
2. 如果某个字段在文本中找不到，将其值设为 null。
3. 数值字段（miss_distance_m, relative_speed_mps, collision_probability）必须是数字类型，不是字符串。
4. primary_norad_id 和 secondary_norad_id 必须是 5 位数字字符串。
5. covariance_present 必须是布尔值 true 或 false。
6. tca_utc 必须是严格的 ISO 8601 格式，如果原文是中文日期（如 2026年4月23日11时45分00秒）请转换为 2026-04-23T11:45:00Z。
7. 中英文关键词映射：「消息编号」→ message_id，「交会事件编号」→ conjunction_id，「NORAD编号」→ norad_id，「最近接近时刻/TCA」→ tca_utc，「最近距离/miss distance」→ miss_distance_m，「相对速度/relative speed」→ relative_speed_mps，「碰撞概率/collision probability」→ collision_probability，「参考系/reference frame」→ reference_frame，「协方差/covariance」→ covariance_present。
"""

USER_PROMPT_TEMPLATE = "请从以下文本中提取 CDM 字段：\n\n{text}"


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
