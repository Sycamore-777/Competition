ALLOWED_TOOLS = {
    "get_task_context",
    "parse_document",
    "extract_event_fields",
    "recommend_action",
    "generate_report",
}

DEFAULT_PLAN_STEPS = [
    {
        "step_name": "document_parsing",
        "tool": "parse_document",
        "description": "解析输入文档，生成统一文档中间表示。",
        "required": True,
    },
    {
        "step_name": "field_extraction",
        "tool": "extract_event_fields",
        "description": "抽取碰撞预警关键字段与证据位置。",
        "required": True,
    },
    {
        "step_name": "action_advisory",
        "tool": "recommend_action",
        "description": "结合字段、策略和物理校验生成处置建议。",
        "required": True,
    },
    {
        "step_name": "report_generation",
        "tool": "generate_report",
        "description": "组装结构化结果和 Markdown 分析简报。",
        "required": True,
    },
]

KEY_FIELDS = {
    "primary_object",
    "secondary_object",
    "tca",
    "miss_distance",
    "collision_probability",
}

FIELD_ALIASES = {
    "目标标识": "primary_object",
    "碰撞对象": "secondary_object",
    "最近接近时间": "tca",
    "最小距离": "miss_distance",
    "碰撞概率": "collision_probability",
}

FIELD_CONFIDENCE_MIN = 0.7
ACTION_CONFIDENCE_MIN = 0.7
