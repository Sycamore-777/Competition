from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.tools import _rule_based_recommendation
from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_ACTION_RECOMMENDATION, MOCK_STRATEGIES

router = APIRouter()


class ActionRequest(BaseModel):
    fields: list[dict] = Field(default_factory=list)
    strategy_config: dict = Field(default_factory=dict)
    task_constraints: dict = Field(default_factory=dict)


@router.post("/validator/action", response_model=APIResponse)
async def generate_action(body: ActionRequest):
    return APIResponse(
        message="Action recommendation generated",
        data=_rule_based_recommendation(body.fields),
    )


@router.post("/validator/multi-agent-eval", response_model=APIResponse)
async def multi_agent_eval():
    return APIResponse(
        message="Multi-agent evaluation completed (mock)",
        data=MOCK_ACTION_RECOMMENDATION["multi_agent_eval"],
    )


@router.get("/validator/strategies", response_model=APIResponse)
async def get_strategies():
    return APIResponse(data=MOCK_STRATEGIES)
