from enum import Enum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class TaskType(str, Enum):
    DOCUMENT_PARSE = "document_parse"
    COLLISION_ANALYSIS = "collision_analysis"
    ACTION_ADVISORY = "action_advisory"
    COMPREHENSIVE = "comprehensive"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    MANUAL_REVIEW = "manual_review"


class StepName(str, Enum):
    CONTEXT_LOADING = "context_loading"
    PLANNING = "planning"
    DOCUMENT_PARSING = "document_parsing"
    FIELD_EXTRACTION = "field_extraction"
    ACTION_ADVISORY = "action_advisory"
    REPORT_GENERATION = "report_generation"
    RESULT_GENERATION = "result_generation"
    MANUAL_REVIEW = "manual_review"
    FINALIZATION = "finalization"


class APIResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "success"
    data: T | None = None


STEP_LABELS = {
    StepName.CONTEXT_LOADING: "上下文加载",
    StepName.PLANNING: "任务规划",
    StepName.DOCUMENT_PARSING: "文档解析",
    StepName.FIELD_EXTRACTION: "字段抽取",
    StepName.ACTION_ADVISORY: "处置建议",
    StepName.REPORT_GENERATION: "报告生成",
    StepName.RESULT_GENERATION: "结果生成",
    StepName.MANUAL_REVIEW: "人工复核",
    StepName.FINALIZATION: "结果回写",
}
