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
    DOCUMENT_PARSING = "document_parsing"
    FIELD_EXTRACTION = "field_extraction"
    ACTION_ADVISORY = "action_advisory"
    RESULT_GENERATION = "result_generation"


class APIResponse(BaseModel, Generic[T]):
    code: int = 200
    message: str = "success"
    data: T | None = None


STEP_LABELS = {
    StepName.DOCUMENT_PARSING: "文档解析",
    StepName.FIELD_EXTRACTION: "字段抽取",
    StepName.ACTION_ADVISORY: "处置建议",
    StepName.RESULT_GENERATION: "结果生成",
}
