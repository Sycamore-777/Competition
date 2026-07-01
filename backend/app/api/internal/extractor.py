from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_EXTRACTED_FIELDS

router = APIRouter()


class ExtractEventRequest(BaseModel):
    doc_id: str | None = None
    target_fields: list[str] = Field(default_factory=list)


@router.post("/extractor/event", response_model=APIResponse)
async def extract_event(body: ExtractEventRequest):
    missing_fields = body.target_fields or [
        "primary_object",
        "secondary_object",
        "tca",
        "miss_distance",
        "collision_probability",
    ]
    return APIResponse(
        message="No production extractor is configured for this document",
        data={
            "fields": [],
            "missing_fields": missing_fields,
            "overall_confidence": 0.0,
            "warnings": ["内部字段抽取服务未配置，未使用示例数据回填。"],
        },
    )


@router.get("/extractor/find", response_model=APIResponse)
async def find_fields():
    return APIResponse(
        data={"matched": MOCK_EXTRACTED_FIELDS[:3], "total": len(MOCK_EXTRACTED_FIELDS)},
    )


@router.post("/extractor/update", response_model=APIResponse)
async def update_fields():
    return APIResponse(
        message="Fields updated (mock)",
        data={"updated": True},
    )
