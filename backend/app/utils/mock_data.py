from typing import Any

MOCK_PARSED_DOCUMENT: dict[str, Any] = {
    "doc_id": "doc-mock-001",
    "pages": [
        {
            "page_num": 1,
            "paragraphs": [
                {"text": "空间碎片碰撞预警报告", "type": "title"},
                {"text": "报告编号: CW-2024-0315-001", "type": "metadata"},
                {"text": "生成时间: 2024-03-15 08:00:00 UTC", "type": "metadata"},
            ],
            "tables": [],
        },
        {
            "page_num": 2,
            "paragraphs": [
                {
                    "text": "本次预警事件涉及目标卫星 SAT-2024-0732 与空间碎片 DEB-2019-4455 的接近事件。",
                    "type": "body",
                },
                {
                    "text": "轨道根数历元: 2024-03-14T00:00:00Z",
                    "type": "body",
                },
            ],
            "tables": [
                {
                    "headers": ["参数", "数值"],
                    "rows": [
                        ["半长轴 (km)", "6778.137"],
                        ["偏心率", "0.001245"],
                        ["轨道倾角 (deg)", "97.456"],
                    ],
                }
            ],
        },
        {
            "page_num": 3,
            "paragraphs": [
                {
                    "text": "目标标识: SAT-2024-0732",
                    "type": "body",
                },
                {
                    "text": "碰撞碎片标识: DEB-2019-4455",
                    "type": "body",
                },
            ],
            "tables": [],
        },
        {
            "page_num": 5,
            "paragraphs": [
                {
                    "text": "最小距离: 0.342 km",
                    "type": "body",
                },
                {
                    "text": "碰撞概率: 1.87×10⁻³",
                    "type": "body",
                },
                {
                    "text": "参考坐标系: J2000/TEME",
                    "type": "body",
                },
                {
                    "text": "协方差信息: 3-sigma 椭球",
                    "type": "body",
                },
            ],
            "tables": [
                {
                    "headers": ["参数", "值"],
                    "rows": [
                        ["TCA", "2024-03-15T08:32:00Z"],
                        ["最小距离", "0.342 km"],
                        ["碰撞概率", "1.87e-3"],
                    ],
                }
            ],
        },
    ],
}

MOCK_EXTRACTED_FIELDS: list[dict[str, Any]] = [
    {"name": "事件编号", "value": "EVT-2024-0001", "unit": ""},
    {"name": "目标标识", "value": "SAT-2024-0732", "unit": ""},
    {"name": "碰撞对象", "value": "DEB-2019-4455", "unit": ""},
    {"name": "最小距离", "value": 0.342, "unit": "km"},
    {"name": "碰撞概率", "value": 1.87e-3, "unit": ""},
    {"name": "参考坐标系", "value": "J2000/TEME", "unit": ""},
    {"name": "协方差信息", "value": "3-sigma 椭球", "unit": ""},
    {"name": "最近接近时间", "value": "2024-03-15T08:32:00Z", "unit": ""},
    {"name": "雷达截面积", "value": 0.15, "unit": "m²"},
    {"name": "轨道历元", "value": "2024-03-14T00:00:00Z", "unit": ""},
]

MOCK_ACTION_RECOMMENDATION: dict[str, Any] = {
    "recommendation_type": "immediate_evade",
    "confidence": 0.92,
    "reasoning": "碰撞概率 0.187% 超过 0.1% 预警阈值，最小距离 0.342 km 低于 1 km 安全包络。建议立即执行规避机动。",
    "matched_rules": [
        {
            "rule_id": "R-001",
            "rule_name": "高概率阈值规则",
            "condition": "Pc > 1e-3",
            "threshold": "1e-3",
            "actual": "1.87e-3",
        },
        {
            "rule_id": "R-003",
            "rule_name": "近距离接近规则",
            "condition": "D < 1km",
            "threshold": "1.0 km",
            "actual": "0.342 km",
        },
    ],
    "multi_agent_eval": {
        "risk_assessment": {
            "score": 0.89,
            "level": "high",
            "detail": "碰撞概率超过红色预警阈值，风险等级为高。",
        },
        "constraint_check": {
            "pass": True,
            "violations": [],
            "fuel_remaining": "62%",
            "maneuver_capability": "available",
        },
        "strategy_match": {
            "strategy": "紧急规避升轨",
            "priority": "critical",
            "estimated_dv": "0.8 m/s",
        },
        "consensus": {
            "agreement": 0.91,
            "dissenting_agents": 0,
            "final_decision": "immediate_evade",
        },
    },
}

MOCK_EVIDENCE_MAP: list[dict[str, Any]] = [
    {"field": "事件编号", "source": "collision_report.pdf", "page": 1, "paragraph": 1},
    {"field": "目标标识", "source": "collision_report.pdf", "page": 3, "paragraph": 1},
    {"field": "碰撞对象", "source": "collision_report.pdf", "page": 3, "paragraph": 2},
    {"field": "最小距离", "source": "collision_report.pdf", "page": 5, "paragraph": 1},
    {"field": "碰撞概率", "source": "collision_report.pdf", "page": 5, "paragraph": 2},
    {"field": "参考坐标系", "source": "collision_report.pdf", "page": 5, "paragraph": 3},
    {"field": "协方差信息", "source": "collision_report.pdf", "page": 5, "paragraph": 4},
    {"field": "最近接近时间", "source": "collision_report.pdf", "page": 5, "paragraph": 0},
    {"field": "雷达截面积", "source": "collision_report.pdf", "page": 2, "paragraph": 1},
    {"field": "轨道历元", "source": "collision_report.pdf", "page": 2, "paragraph": 2},
]

MOCK_REPORT_SUMMARY: dict[str, Any] = {
    "title": "空间碰撞预警处置分析简报",
    "event_id": "EVT-2024-0001",
    "conclusion": "立即规避",
    "confidence": 0.92,
    "total_time_seconds": 8.5,
    "generated_at": "2024-03-15T08:32:15Z",
}

MOCK_STRATEGIES: list[dict[str, Any]] = [
    {
        "strategy_id": "S-001",
        "name": "持续跟踪",
        "description": "加强观测频率，持续监控目标态势",
        "condition": "Pc < 1e-4 且 D > 1km",
        "priority": "low",
    },
    {
        "strategy_id": "S-002",
        "name": "轨道维持",
        "description": "微调轨道保持安全距离",
        "condition": "1e-4 <= Pc < 1e-3 且 0.5km < D <= 1km",
        "priority": "medium",
    },
    {
        "strategy_id": "S-003",
        "name": "紧急规避升轨",
        "description": "执行升轨机动规避碰撞",
        "condition": "Pc >= 1e-3 或 D <= 0.5km",
        "priority": "critical",
    },
    {
        "strategy_id": "S-004",
        "name": "紧急规避降轨",
        "description": "执行降轨机动规避碰撞",
        "condition": "Pc >= 1e-3 且升轨条件不满足",
        "priority": "critical",
    },
]
