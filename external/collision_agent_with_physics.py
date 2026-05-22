import os
import json
import time
from datetime import datetime, timedelta, timezone
from math import sqrt
from typing import Dict, Any, List
from pydantic import BaseModel, Field
from fastapi import FastAPI, status
from openai import OpenAI
import uvicorn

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

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

mission_constraints = {
    "max_collision_probability": 0.0001,
    "max_miss_distance_m": 1000
}

# 模拟数据库：增加了 TLE 两行根数数据 (这里用测试数据替代)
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

def calculate_dynamic_closest_distance(primary_id: str, secondary_id: str, tca_utc: str) -> dict:
    """根据 TLE 和预警时间，实时计算局部最小距离"""
    if primary_id not in satellite_db or secondary_id not in satellite_db:
        return {"error": "数据库缺少TLE，无法执行物理二次校验"}

    tca_dt = parse_time(tca_utc)
    # 选取 TCA 前后各 10 分钟作为计算窗口，步长 10 秒
    start_dt = tca_dt - timedelta(minutes=10)
    stop_dt = tca_dt + timedelta(minutes=10)

    tle_1 = satellite_db[primary_id]["TLE"]
    tle_2 = satellite_db[secondary_id]["TLE"]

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
                "calc_relative_speed_mps": round(speed_mps, 2)
            }
    return closest or {"error": "轨道递推失败"}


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
            response = client.chat.completions.create(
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
        请结合【外部CDM报告数据】和【内部SGP4物理校验数据】，定量评估风险。如果两者差距极大，需在reasoning中说明。
        严格输出JSON: {"risk_level": "CRITICAL"|"SAFE", "reasoning": "理由", "hit_rules": []}"""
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
        sys_prompt = """你是指挥官。最终指令只能是:"立即躲避","继续观测"或"人工复核"。严格JSON: {"final_suggestion": "指令", "confidence": 0.95, "commander_summary": "总结"}"""
        super().__init__("共识决策智能体", sys_prompt)

    def evaluate(self, r1: dict, r2: dict, r3: dict) -> dict:
        return self.think(f"1.风险:{json.dumps(r1)}\n2.约束:{json.dumps(r2)}\n3.策略:{json.dumps(r3)}")


def serialize_to_text(conjunction_id: str, calc_data: dict, outputs: dict) -> str:
    """生成扁平化的融合分析纯文本报告"""
    traces = outputs.get("traces", {})
    text_report = (
        f"【空间交会碰撞事件综合评估报告 - 编号: {conjunction_id}】\n\n"
        f"一、指挥官终审意见\n"
        f"最终建议: {outputs.get('final_suggestion')}\n"
        f"系统置信度: {float(outputs.get('confidence', 0.0)) * 100:.1f}%\n"
        f"摘要: {outputs.get('commander_summary')}\n\n"
        f"二、物理引擎校验结果 (基于 SGP4 TLE 动态计算)\n"
    )
    if "error" not in calc_data:
        text_report += f"计算所得最小距离: {calc_data.get('calc_miss_distance_m')} m (发生于 {calc_data.get('calc_tca')})\n\n"
    else:
        text_report += f"物理校验状态: {calc_data.get('error')}\n\n"

    text_report += f"三、多智能体协同推理链路\n"
    for step_name, trace_data in traces.items():
        text_report += f" ├─ [{step_name}]:\n"
        for key, value in trace_data.items():
            val_str = "、".join(value) if isinstance(value, list) else str(value)
            text_report += f" │   └── {key}: {val_str}\n"
    text_report += "\n评估结束。"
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
        # Step 0: 物理引擎独立计算验证
        primary_id = cdm.get("primary_norad_id")
        secondary_id = cdm.get("secondary_norad_id")
        print(f"⏳ TLE calculate_dynamic_closest_distance...")
        calc_metrics = calculate_dynamic_closest_distance(primary_id, secondary_id, cdm.get("tca_utc", "2026-04-23T11:45:00Z"))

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
        final_res["traces"] = {"风险评估": risk_res, "约束核查": constraint_res, "策略规划": strategy_res}

        # 拼装最终纯文本
        report_text = serialize_to_text(cdm["conjunction_id"], calc_metrics, final_res)

        return PluginOutputSchema(
            code=200,
            data={"analysis_report": report_text, "llm_usage": llm_usage},
            retryable=False,
        )

    except RuntimeError as re:
        return PluginOutputSchema(code=502, message=str(re), data={"report":"链路异常"}, retryable=True)
    except Exception as e:
        return PluginOutputSchema(code=500, message=str(e), data={"report":"内部崩溃"}, retryable=False)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
