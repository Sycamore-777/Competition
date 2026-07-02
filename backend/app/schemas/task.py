from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.schemas.common import StepName, TaskStatus, TaskType


class StrategyConfig(BaseModel):
    auto_retry: bool = True
    max_retries: int = 3
    timeout: int = 600
    precision: str = "standard"


class StepStatusInfo(BaseModel):
    status: str = "wait"
    started_at: str | None = None
    finished_at: str | None = None
    duration: float | None = None
    error: str | None = None


class TaskCreateResponse(BaseModel):
    task_id: str
    status: TaskStatus
    created_at: datetime


class TaskStatusResponse(BaseModel):
    task_id: str
    task_type: TaskType
    status: TaskStatus
    current_step: StepName | None = None
    step_statuses: dict[str, StepStatusInfo]
    input_files: list[dict[str, Any]]
    input_url: str | None = None
    strategy_config: StrategyConfig | None = None
    retry_count: int = 0
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class MatchedRule(BaseModel):
    rule_id: str
    rule_name: str
    condition: str
    threshold: str
    actual: str


class MultiAgentEval(BaseModel):
    risk_assessment: dict[str, Any]
    constraint_check: dict[str, Any]
    strategy_match: dict[str, Any]
    consensus: dict[str, Any]


class ActionRecommendation(BaseModel):
    recommendation_type: str
    confidence: float
    reasoning: str
    matched_rules: list[MatchedRule]
    multi_agent_eval: MultiAgentEval | None = None
    skill_pack: dict[str, Any] | None = None
    skill_profile: dict[str, Any] | None = None
    validation_harness: dict[str, Any] | None = None
    mineru_quality: dict[str, Any] | None = None
    plugin_status: str | None = None
    plugin_status_label: str | None = None
    plugin_error: str | None = None
    plugin_analysis_report: str | None = None
    plugin_physics_check: dict[str, Any] | None = None
    plugin_final_suggestion: str | None = None
    plugin_commander_summary: str | None = None
    plugin_llm_usage: list[dict[str, Any]] | None = None
    plugin_llm_error: str | None = None
    manual_review_required: bool = False
    manual_review_reason: str | None = None


class EvidenceItem(BaseModel):
    field: str
    source: str
    page: int
    paragraph: int
    text: str | None = None
    confidence: float | None = None


class ExtractedField(BaseModel):
    name: str
    value: Any
    unit: str = ""


class TaskResultResponse(BaseModel):
    task_id: str
    extracted_fields: list[ExtractedField]
    action_recommendation: ActionRecommendation
    evidence_map: list[EvidenceItem]
    report_path: str | None = None
    summary: dict[str, Any]
    report_markdown: str | None = None
    agent_trace_summary: dict[str, Any] | None = None


class TaskRetryResponse(BaseModel):
    task_id: str
    status: TaskStatus
    retry_count: int
    message: str
