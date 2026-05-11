from fastapi import APIRouter

from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_ACTION_RECOMMENDATION, MOCK_STRATEGIES

router = APIRouter()


@router.post("/validator/action", response_model=APIResponse)
async def generate_action():
    return APIResponse(
        message="Action recommendation generated (mock)",
        data=MOCK_ACTION_RECOMMENDATION,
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
