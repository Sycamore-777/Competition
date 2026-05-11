from fastapi import APIRouter

from app.schemas.common import APIResponse
from app.utils.mock_data import MOCK_REPORT_SUMMARY

router = APIRouter()


@router.post("/report/generate", response_model=APIResponse)
async def generate_report():
    return APIResponse(
        message="Report generated (mock)",
        data={"report_path": f"/data/report/mock-report.json", "summary": MOCK_REPORT_SUMMARY},
    )
