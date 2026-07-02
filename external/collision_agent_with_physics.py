import os
import json
import time
import sys
from datetime import datetime, timedelta, timezone
from math import sqrt
from pathlib import Path
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from fastapi import FastAPI, status
import uvicorn

sys.path.append(str(Path(__file__).resolve().parent))

from config_loader import ensure_utf8_stdio, load_project_env

ensure_utf8_stdio()
load_project_env()

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

# 尝试导入 SGP4 物理计算库
try:
    from sgp4.api import Satrec, jday
except ImportError:
    raise RuntimeError("请先安装 sgp4 库: pip install sgp4")

# ==========================================
# 0. 外部大模型 API 与 数据库依赖
# ==========================================
API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_BASE_URL")
MODEL_NAME = os.getenv("OPENAI_MODEL", "Qwen/Qwen3-8B")

client = None


def get_client() -> OpenAI:
    global client
    if OpenAI is None:
        raise RuntimeError("openai 未安装。请执行: pip install -r backend/requirements.txt")
    if not API_KEY:
        raise RuntimeError("OPENAI_API_KEY 未配置，请在 backend/.env 中填写")
    if client is None:
        client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    return client

mission_constraints = {
    "max_collision_probability": 0.0001,
    "max_miss_distance_m": 1000,
    "physics_distance_ratio_conflict": 10,
    "physics_tca_delta_conflict_seconds": 300,
}

# 正式物理校验只使用用户输入的 TLE。下面的示例档案仅保留给平台约束核查，不参与 SGP4。
TLE_SOURCE = "用户输入 TLE"
satellite_db = {
    "30671": {
        "OBJECT_NAME": "FENGYUN-1C-DEB", "OBJECT_TYPE": "DEBRIS",
        "TLE": [
            "1 30671U 99025C   26112.50000000  .00000023  00000-0  28098-4 0  4753",
            "2 30671  34.2682 331.5174 1849676 331.7664  19.3264 10.82419157413660"
        ]
    },
    "43210": {
        "OBJECT_NAME": "TEST-SAT-A", "OBJECT_TYPE": "PAYLOAD", "MEAN_MOTION": 15.11,
        "TLE": [
            "1 43210U 18001A   26112.50000000  .00000023  00000-0  28098-4 0  4753",
            "2 43210  34.2682 331.5174 1849676 331.7664  49.3264 10.82419157413663"
        ]
    }
}

# ==========================================
# 1. 物理轨道计算核心工具集 (移植自 orbit_tools.py)
# ==========================================
EARTH_RADIUS_KM = 6378.137

def parse_time(value: datetime):
    if isinstance(value, datetime):
        dt = value
    else:
        text = value.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def format_time(value: datetime) -> str:
    return parse_time(value).isoformat(timespec="seconds").replace("+00:00", "Z")

def norm(vector: list[float]) -> float:
    return sqrt(sum(v * v for v in vector))

def vector_sub(a: list[float], b: list[float]) -> list[float]:
    return [a[i] - b[i] for i in range(3)]

def iter_times(start: datetime, stop: datetime, step_seconds: float):
    current = start
    step = timedelta(seconds=step_seconds)
    while current <= stop:
        yield current
        current += step

def propagate_tle(tle: list[str], start: datetime, stop: datetime, step_seconds: float) -> list[dict]:
    satellite = Satrec.twoline2rv(tle[0].strip(), tle[1].strip())
    samples = []
    for epoch in iter_times(start, stop, step_seconds):
        second = epoch.second + epoch.microsecond / 1e6
        jd, fraction = jday(epoch.year, epoch.month, epoch.day, epoch.hour, epoch.minute, second)
        err, pos, vel = satellite.sgp4(jd, fraction)
        if err == 0:
            samples.append({
                "epoch": format_time(epoch),
                "position_km": pos,
                "velocity_km_s": vel
            })
    return samples

def _normalize_tle_sets(tle_sets: dict | None) -> dict[str, list[str]]:
    normalized: dict[str, list[str]] = {}
    if not isinstance(tle_sets, dict):
        return normalized
    for norad_id, item in tle_sets.items():
        if isinstance(item, dict):
            line1 = item.get("line1")
            line2 = item.get("line2")
        elif isinstance(item, list) and len(item) >= 2:
            line1, line2 = item[0], item[1]
        else:
            continue
        if line1 and line2:
            normalized[str(norad_id)] = [str(line1).strip(), str(line2).strip()]
    return normalized


def calculate_dynamic_closest_distance(primary_id: str, secondary_id: str, tca_utc: str, tle_sets: dict | None = None) -> dict:
    """根据 TLE 和预警时间，实时计算局部最小距离"""
    user_tles = _normalize_tle_sets(tle_sets)
    if not primary_id or not secondary_id or primary_id not in user_tles or secondary_id not in user_tles:
        return {
            "status": "skipped",
            "error": "用户未提供完整 TLE，未执行 SGP4 物理校验。",
            "tle_source": TLE_SOURCE,
        }

    tca_dt = parse_time(tca_utc)
    # 选取 TCA 前后各 10 分钟作为计算窗口，步长 10 秒
    start_dt = tca_dt - timedelta(minutes=10)
    stop_dt = tca_dt + timedelta(minutes=10)

    tle_1 = user_tles[primary_id]
    tle_2 = user_tles[secondary_id]

    states_1 = propagate_tle(tle_1, start_dt, stop_dt, 10.0)
    states_2 = propagate_tle(tle_2, start_dt, stop_dt, 10.0)

    closest = None
    for s1, s2 in zip(states_1, states_2):
        rel_pos = vector_sub(s2["position_km"], s1["position_km"])
        rel_vel = vector_sub(s2["velocity_km_s"], s1["velocity_km_s"])
        dist_m = norm(rel_pos) * 1000  # 转换为米
        speed_mps = norm(rel_vel) * 1000

        if closest is None or dist_m < closest["calc_miss_distance_m"]:
            closest = {
                "calc_tca": s1["epoch"],
                "calc_miss_distance_m": round(dist_m, 2),
                "calc_relative_speed_mps": round(speed_mps, 2),
                "tle_source": TLE_SOURCE,
            }
    return closest or {"error": "轨道递推失败"}


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _external_miss_distance_m(cdm_data: dict) -> float | None:
    distance = _as_float(cdm_data.get("miss_distance_m"))
    if distance is not None:
        return distance
    distance = _as_float(cdm_data.get("miss_distance"))
    if distance is None:
        return None
    unit = str(cdm_data.get("miss_distance_unit") or cdm_data.get("unit") or "m").strip().lower()
    return distance * 1000 if unit in {"km", "公里"} else distance


def _time_delta_seconds(left: str | None, right: str | None) -> int | None:
    if not left or not right:
        return None
    try:
        return int(abs((parse_time(left) - parse_time(right)).total_seconds()))
    except Exception:
        return None


def assess_physics_consistency(cdm_data: dict, calc_data: dict) -> dict:
    external_distance = _external_miss_distance_m(cdm_data)
    calc_distance = _as_float(calc_data.get("calc_miss_distance_m")) if calc_data else None
    external_tca = cdm_data.get("tca_utc")
    calc_tca = calc_data.get("calc_tca") if calc_data else None
    tca_delta = _time_delta_seconds(external_tca, calc_tca)

    if calc_data and calc_data.get("status") == "skipped":
        return {
            "status": "skipped",
            "message": calc_data.get("error") or "用户未提供完整 TLE，未执行 SGP4 物理校验。",
            "tle_source": calc_data.get("tle_source") or TLE_SOURCE,
        }
    if not calc_data or calc_data.get("error"):
        return {
            "status": "unavailable",
            "message": calc_data.get("error") if calc_data else "物理校验未返回结果",
            "tle_source": TLE_SOURCE,
        }
    if external_distance is None or calc_distance is None:
        return {
            "status": "insufficient_data",
            "message": "缺少外部 CDM 或用户 TLE SGP4 距离，无法进行一致性核查。",
            "external_miss_distance_m": external_distance,
            "calc_miss_distance_m": calc_distance,
            "external_tca_utc": external_tca,
            "calc_tca_utc": calc_tca,
            "tca_delta_seconds": tca_delta,
            "tle_source": calc_data.get("tle_source") or TLE_SOURCE,
        }

    distance_delta = abs(calc_distance - external_distance)
    if min(external_distance, calc_distance) > 0:
        distance_ratio = max(external_distance, calc_distance) / min(external_distance, calc_distance)
    else:
        distance_ratio = None

    distance_conflict = (
        distance_ratio is not None
        and distance_ratio >= mission_constraints["physics_distance_ratio_conflict"]
    )
    tca_conflict = (
        tca_delta is not None
        and tca_delta >= mission_constraints["physics_tca_delta_conflict_seconds"]
    )
    status_value = "conflict" if distance_conflict or tca_conflict else "consistent"
    if status_value == "conflict":
        message = (
            "用户提供的 TLE 经 SGP4 推算后与外部 CDM 差异显著；"
            "当前不输出单一自动处置结论。"
        )
    else:
        message = "用户提供的 TLE 经 SGP4 推算后与外部 CDM 在当前阈值下未发现显著冲突。"

    return {
        "status": status_value,
        "message": message,
        "external_miss_distance_m": round(external_distance, 2),
        "calc_miss_distance_m": round(calc_distance, 2),
        "distance_delta_m": round(distance_delta, 2),
        "distance_ratio": round(distance_ratio, 2) if distance_ratio is not None else None,
        "external_tca_utc": external_tca,
        "calc_tca_utc": calc_tca,
        "tca_delta_seconds": tca_delta,
        "tle_source": calc_data.get("tle_source") or TLE_SOURCE,
    }


# ==========================================
# 2. 多智能体架构内核 (包含接口协议)
# ==========================================
class PluginInputSchema(BaseModel):
    task_id: str
    log_id: str
    input_data: Dict[str, Any] = Field(..., alias="input")

class PluginOutputSchema(BaseModel):
    code: int = 200
    message: str = "success"
    data: Dict[str, Any] = {}
    retryable: bool = False

class BaseLLMAgent:
    def __init__(self, name: str, system_prompt: str):
        self.name = name
        self.system_prompt = system_prompt

    def think(self, user_prompt: str) -> dict:
        print(f"⏳ [{self.name}] 正在思考中...")
        started = time.time()
        try:
            response = get_client().chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=300.0
            )
            res_text = response.choices[0].message.content.strip()
            # 容错清理 Markdown
            if res_text.startswith("```json"): res_text = res_text.replace("```json", "", 1)
            if res_text.endswith("```"): res_text = res_text.rsplit("```", 1)[0]
            parsed = json.loads(res_text.strip())
            usage = getattr(response, "usage", None)
            if hasattr(usage, "model_dump"):
                usage_data = usage.model_dump()
            elif isinstance(usage, dict):
                usage_data = usage
            else:
                usage_data = {
                    "prompt_tokens": getattr(usage, "prompt_tokens", None),
                    "completion_tokens": getattr(usage, "completion_tokens", None),
                    "total_tokens": getattr(usage, "total_tokens", None),
                } if usage else {}
            parsed["_llm_usage"] = {
                "agent": self.name,
                "model": getattr(response, "model", None) or MODEL_NAME,
                "duration": round(time.time() - started, 2),
                **usage_data,
            }
            return parsed
        except Exception as e:
            raise RuntimeError(f"[{self.name}] 网络异常: {str(e)}")

class RiskAssessmentAgent(BaseLLMAgent):
    def __init__(self):
        sys_prompt = """你是一名高级空间安全风险评估分析师。
        请结合【外部CDM报告数据】和【用户TLE SGP4物理校验数据】定量评估风险。
        如果未提供TLE或未执行SGP4，只能基于CDM字段判断，并需在reasoning中说明。
        如果CDM与用户TLE推算差异显著，应输出数据冲突判断，不要建议人工复核。
        严格输出JSON: {"risk_level": "CRITICAL"|"WARNING"|"SAFE"|"CONFLICT", "reasoning": "理由", "hit_rules": []}"""
        super().__init__("风险评估智能体", sys_prompt)

    def evaluate(self, cdm_data: dict, calc_data: dict, constraints: dict) -> dict:
        user_prompt = f"外部CDM数据：\n{json.dumps(cdm_data)}\n\n内部物理校验数据:\n{json.dumps(calc_data)}\n\n约束阈值:\n{json.dumps(constraints)}"
        return self.think(user_prompt)

class ConstraintCheckingAgent(BaseLLMAgent):
    def __init__(self):
        sys_prompt = """你是卫星平台约束核查专家。严格输出JSON: {"is_maneuverable": true|false, "opinion": "核查意见"}"""
        super().__init__("约束核查智能体", sys_prompt)

    def evaluate(self, secondary_id: str, context_db: dict) -> dict:
        sat_info = context_db.get(str(secondary_id), {"OBJECT_TYPE": "UNKNOWN"})
        user_prompt = f"卫星ID: {secondary_id}\n档案: {json.dumps(sat_info)}"
        return self.think(user_prompt)

class StrategyMatchingAgent(BaseLLMAgent):
    def __init__(self):
        sys_prompt = """你是策略专家。综合风险与约束，输出策略。严格JSON: {"strategy": "EVADE"|"CONTINUE_OBSERVE"|"HUMAN_REVIEW", "reasoning": "理由"}"""
        super().__init__("策略匹配智能体", sys_prompt)

    def evaluate(self, risk_res: dict, constraint_res: dict) -> dict:
        return self.think(f"风险: {json.dumps(risk_res)}\n约束: {json.dumps(constraint_res)}")

class ConsensusDecisionAgent(BaseLLMAgent):
    def __init__(self):
        sys_prompt = """你是碰撞预警处置结论生成器。最终结论只能是:"立即规避","轨道维持","继续观测","数据冲突"或"数据不足"。
        不要输出“人工复核”。严格JSON: {"final_suggestion": "结论", "confidence": 0.95, "commander_summary": "总结"}"""
        super().__init__("共识决策智能体", sys_prompt)

    def evaluate(self, r1: dict, r2: dict, r3: dict) -> dict:
        return self.think(f"1.风险:{json.dumps(r1)}\n2.约束:{json.dumps(r2)}\n3.策略:{json.dumps(r3)}")


def _bounded_confidence(value: Any, default: float = 0.6) -> float:
    number = _as_float(value)
    if number is None:
        return default
    return max(0.0, min(1.0, number))


def _deterministic_outputs(cdm_data: dict, calc_data: dict, physics_check: dict, llm_error: str | None = None) -> dict:
    external_distance = _external_miss_distance_m(cdm_data)
    probability = _as_float(cdm_data.get("collision_probability"))
    external_risk = (
        (probability is not None and probability >= mission_constraints["max_collision_probability"])
        or (external_distance is not None and external_distance <= mission_constraints["max_miss_distance_m"])
    )
    if physics_check.get("status") == "conflict":
        final_suggestion = "数据冲突"
        confidence = 0.6
        summary = (
            "外部 CDM 与用户提供 TLE 的 SGP4 推算结果差异显著。"
            "当前结论为数据冲突，请确认 CDM、TLE/星历来源和计算模型后再下达处置指令。"
        )
    elif external_risk:
        final_suggestion = "继续观测"
        confidence = 0.78
        summary = "外部 CDM 命中预警阈值，未执行或未发现 SGP4 冲突，建议加强观测并进行轨道维持评估。"
    else:
        final_suggestion = "继续观测"
        confidence = 0.82
        summary = "外部 CDM 未命中高风险阈值，建议继续观测。"
    if llm_error:
        summary = f"{summary} 插件 LLM 子链路不可用：{llm_error}"
    return {
        "final_suggestion": final_suggestion,
        "confidence": confidence,
        "commander_summary": summary,
        "traces": {
            "风险评估": {
                "risk_level": "REVIEW" if physics_check.get("status") == "conflict" else ("WARNING" if external_risk else "SAFE"),
                "reasoning": summary,
                "hit_rules": [
                    item
                    for item, hit in [
                        ("Pc >= 1e-4", probability is not None and probability >= mission_constraints["max_collision_probability"]),
                        ("D <= 1000m", external_distance is not None and external_distance <= mission_constraints["max_miss_distance_m"]),
                    ]
                    if hit
                ],
            },
            "物理一致性": physics_check,
        },
    }


def _enforce_physics_consistency(final_res: dict, cdm_data: dict, calc_data: dict, physics_check: dict) -> dict:
    if physics_check.get("status") != "conflict":
        return final_res
    enforced = dict(final_res)
    enforced["final_suggestion"] = "数据冲突"
    enforced["confidence"] = min(_bounded_confidence(enforced.get("confidence")), 0.6)
    enforced["commander_summary"] = (
        "外部 CDM 与用户提供 TLE 的 SGP4 推算结果差异显著，最终结论调整为数据冲突；"
        "请确认 CDM、TLE/星历来源和计算模型后再下达自动处置指令。"
    )
    return enforced


def serialize_to_text(
    conjunction_id: str,
    calc_data: dict,
    outputs: dict,
    physics_check: dict | None = None,
    llm_error: str | None = None,
) -> str:
    """生成面向用户的融合分析纯文本报告"""
    traces = outputs.get("traces", {})
    text_report = (
        f"【空间交会碰撞事件综合评估 - 编号: {conjunction_id}】\n\n"
        f"一、综合结论\n"
        f"综合结论: {outputs.get('final_suggestion')}\n"
        f"可信度: {float(outputs.get('confidence', 0.0)) * 100:.1f}%\n"
        f"说明: {outputs.get('commander_summary')}\n\n"
        f"二、SGP4 物理校验\n"
    )
    if calc_data.get("status") == "skipped":
        text_report += "状态: 未执行。原因: 用户未提供完整 TLE。\n\n"
    elif "error" not in calc_data:
        text_report += f"状态: 已执行。用户 TLE 推算最小距离约 {calc_data.get('calc_miss_distance_m')} m，发生于 {calc_data.get('calc_tca')}。\n\n"
    else:
        text_report += f"状态: 未完成。原因: {calc_data.get('error')}\n\n"

    if physics_check:
        status_label = {
            "skipped": "未执行",
            "consistent": "一致",
            "conflict": "数据冲突",
            "unavailable": "不可用",
            "insufficient_data": "数据不足",
        }.get(physics_check.get("status"), physics_check.get("status"))
        text_report += (
            "三、一致性说明\n"
            f"状态: {status_label}\n"
            f"说明: {physics_check.get('message')}\n"
        )
        if physics_check.get("status") in {"consistent", "conflict"}:
            text_report += (
                f"CDM 最小距离: {physics_check.get('external_miss_distance_m')} m\n"
                f"用户 TLE 推算最小距离: {physics_check.get('calc_miss_distance_m')} m\n"
                f"TCA 差异: {physics_check.get('tca_delta_seconds')} s\n"
            )
        text_report += "\n"
    if llm_error:
        text_report += f"智能分析链路提示: {llm_error}\n\n"

    risk_trace = traces.get("风险评估") if isinstance(traces, dict) else None
    if isinstance(risk_trace, dict) and risk_trace.get("reasoning"):
        text_report += f"四、风险判断摘要\n{risk_trace.get('reasoning')}\n\n"
    text_report += "评估结束。"
    return text_report


def collect_usage(*results: dict) -> list[dict]:
    usage = []
    for result in results:
        item = result.get("_llm_usage") if isinstance(result, dict) else None
        if item:
            usage.append(item)
    return usage


def strip_internal_usage(value: dict) -> dict:
    if not isinstance(value, dict):
        return value
    cleaned = dict(value)
    cleaned.pop("_llm_usage", None)
    return cleaned

# ==========================================
# 3. FastAPI 插件挂载点
# ==========================================
app = FastAPI(title="物理计算+大模型混合 碰撞处置插件")

@app.post("/api/v1/plugin/disposal", response_model=PluginOutputSchema)
async def process_disposal_plugin(payload: PluginInputSchema):
    cdm = payload.input_data
    if "conjunction_id" not in cdm:
        return PluginOutputSchema(code=400, message="缺少 conjunction_id", data={"report":"参数错误"})

    try:
        # Step 0: 仅在用户提供完整 TLE 时执行 SGP4
        primary_id = str(cdm.get("primary_norad_id") or "")
        secondary_id = str(cdm.get("secondary_norad_id") or "")
        user_tles = cdm.get("tles") or cdm.get("tle_sets")
        normalized_tles = _normalize_tle_sets(user_tles)
        if primary_id in normalized_tles and secondary_id in normalized_tles:
            print(f"⏳ TLE calculate_dynamic_closest_distance...")
            calc_metrics = calculate_dynamic_closest_distance(
                primary_id,
                secondary_id,
                cdm.get("tca_utc", "2026-04-23T11:45:00Z"),
                normalized_tles,
            )
        else:
            calc_metrics = {
                "status": "skipped",
                "error": "用户未提供完整 TLE，未执行 SGP4 物理校验。",
                "tle_source": TLE_SOURCE,
            }
        physics_check = assess_physics_consistency(cdm, calc_metrics)

        llm_error = None
        try:
            # Step 1: Agent 管线介入
            r_agent, c_agent, s_agent, d_agent = RiskAssessmentAgent(), ConstraintCheckingAgent(), StrategyMatchingAgent(), ConsensusDecisionAgent()

            # 风险评估：注入物理验证数据
            risk_res = r_agent.evaluate(cdm, calc_metrics, mission_constraints)
            constraint_res = c_agent.evaluate(secondary_id, satellite_db)
            strategy_res = s_agent.evaluate(risk_res, constraint_res)
            final_res = d_agent.evaluate(risk_res, constraint_res, strategy_res)

            llm_usage = collect_usage(risk_res, constraint_res, strategy_res, final_res)
            risk_res = strip_internal_usage(risk_res)
            constraint_res = strip_internal_usage(constraint_res)
            strategy_res = strip_internal_usage(strategy_res)
            final_res = strip_internal_usage(final_res)
            final_res = _enforce_physics_consistency(final_res, cdm, calc_metrics, physics_check)
            final_res["traces"] = {
                "风险评估": risk_res,
                "约束核查": constraint_res,
                "策略规划": strategy_res,
                "物理一致性": physics_check,
            }
        except RuntimeError as re:
            llm_error = str(re)
            llm_usage = []
            final_res = _deterministic_outputs(cdm, calc_metrics, physics_check, llm_error)

        # 拼装最终纯文本
        report_text = serialize_to_text(cdm["conjunction_id"], calc_metrics, final_res, physics_check, llm_error)

        return PluginOutputSchema(
            code=200,
            data={
                "analysis_report": report_text,
                "llm_usage": llm_usage,
                "llm_error": llm_error,
                "physics_check": physics_check,
                "final_suggestion": final_res.get("final_suggestion"),
                "confidence": final_res.get("confidence"),
                "commander_summary": final_res.get("commander_summary"),
            },
            retryable=False,
        )

    except RuntimeError as re:
        return PluginOutputSchema(code=502, message=str(re), data={"report":"链路异常"}, retryable=True)
    except Exception as e:
        return PluginOutputSchema(code=500, message=str(e), data={"report":"内部崩溃"}, retryable=False)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
