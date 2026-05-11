from fastapi import APIRouter

from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_PARSED_DOCUMENT

router = APIRouter()


@router.post("/parser/parse", response_model=APIResponse)
async def parse_document():
    return APIResponse(
        message="Document parsed (mock)",
        data={"doc_id": MOCK_PARSED_DOCUMENT["doc_id"], "pages": len(MOCK_PARSED_DOCUMENT["pages"])},
    )


@router.get("/parser/{doc_id}", response_model=APIResponse)
async def get_parsed_document(doc_id: str):
    return APIResponse(data=MOCK_PARSED_DOCUMENT)
