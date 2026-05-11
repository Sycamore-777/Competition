from fastapi import APIRouter

from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_EXTRACTED_FIELDS

router = APIRouter()


@router.post("/extractor/event", response_model=APIResponse)
async def extract_event():
    return APIResponse(
        message="Event fields extracted (mock)",
        data=MOCK_EXTRACTED_FIELDS,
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
