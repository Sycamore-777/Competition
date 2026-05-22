from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AgentPlanStep(BaseModel):
    step_name: str
    tool: str
    description: str
    required: bool = True


class ManualReviewPolicy(BaseModel):
    missing_key_fields: bool = True
    min_field_confidence: float = 0.7
    min_action_confidence: float = 0.7


class AgentPlanPayload(BaseModel):
    plan_id: str
    model: str = "fixed-plan"
    goal: str
    steps: list[AgentPlanStep]
    raw_plan: dict[str, Any] = Field(default_factory=dict)
    manual_review_policy: ManualReviewPolicy = Field(default_factory=ManualReviewPolicy)
    created_at: datetime | None = None


class StepStatusPayload(BaseModel):
    status: Literal["wait", "running", "completed", "failed", "skipped"]
    started_at: str | None = None
    finished_at: str | None = None
    duration: float | None = None
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolCallPayload(BaseModel):
    tool_call_id: str
    plan_id: str
    tool_name: str
    step_name: str
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    status: Literal["running", "completed", "failed"]
    duration: float | None = None
    error: str | None = None


class ManualReviewPayload(BaseModel):
    reason: str
    detail: dict[str, Any] = Field(default_factory=dict)
    suggested_action: str | None = None


class ArtifactPayload(BaseModel):
    artifact_type: str
    name: str
    ref: str | None = None
    storage_path: str | None = None
    summary: dict[str, Any] = Field(default_factory=dict)


class FinalizePayload(BaseModel):
    result: dict[str, Any]
    agent_trace_summary: dict[str, Any] = Field(default_factory=dict)


class FailPayload(BaseModel):
    error: str
    step: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
