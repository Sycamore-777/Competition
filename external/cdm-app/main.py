import asyncio
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from mineru import extract_text_async
from tasks import task_manager, TaskStatus
from validator import validate_cdm

app = FastAPI(title="CDM Space Conjunction Parser", version="1.0.0")

UPLOAD_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 10 * 1024 * 1024


class CdmValidateRequest(BaseModel):
    cdm_clean: dict = Field(default_factory=dict)


@app.post("/api/v1/cdm/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={
                "code": 1001,
                "msg": "File format error: only PDF files are accepted",
                "data": None,
            },
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        return JSONResponse(
            status_code=400,
            content={
                "code": 1002,
                "msg": f"File too large: max {MAX_FILE_SIZE // (1024 * 1024)}MB allowed",
                "data": None,
            },
        )

    file_id = uuid.uuid4().hex
    safe_name = f"{file_id}_{file.filename}"
    file_path = UPLOAD_DIR / safe_name
    with open(file_path, "wb") as f:
        f.write(content)

    record = await task_manager.create_task(file.filename, str(file_path))

    asyncio.create_task(task_manager.process_task(record))

    return JSONResponse(
        status_code=200,
        content={
            "code": 0,
            "msg": "success",
            "data": {
                "task_id": record.task_id,
                "file_name": record.file_name,
                "upload_time": record.upload_time,
                "parse_status": record.status.value,
            },
        },
    )


@app.get("/api/v1/cdm/query")
async def query_cdm(task_id: str = Query(..., description="Task ID from upload")):
    record = await task_manager.get_task(task_id)
    if record is None:
        return JSONResponse(
            status_code=404,
            content={
                "code": 2001,
                "msg": "Task ID not found",
                "data": None,
            },
        )

    if record.status == TaskStatus.PENDING:
        return JSONResponse(
            status_code=200,
            content={
                "code": 2002,
                "msg": "PDF is still being parsed",
                "data": {
                    "task_id": record.task_id,
                    "parse_status": record.status.value,
                },
            },
        )

    if record.status == TaskStatus.FAILED:
        return JSONResponse(
            status_code=500,
            content={
                "code": record.error_code or 2003,
                "msg": record.error_msg or "MinerU parse failed",
                "data": {
                    "task_id": record.task_id,
                    "parse_status": record.status.value,
                },
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "code": 0,
            "msg": "success",
            "data": record.to_response(),
        },
    )


@app.post("/api/v1/cdm/validate")
async def validate_cdm_endpoint(body: CdmValidateRequest):
    valid, errors = validate_cdm(body.model_dump())

    if valid:
        return JSONResponse(
            status_code=200,
            content={
                "code": 0,
                "msg": "校验通过",
                "data": {
                    "valid": True,
                    "error_list": [],
                },
            },
        )

    return JSONResponse(
        status_code=422,
        content={
            "code": errors[0]["error_code"] if errors else 3001,
            "msg": f"校验失败，共 {len(errors)} 个错误",
            "data": {
                "valid": False,
                "error_list": errors,
            },
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/v1/cdm/debug_text")
async def debug_text(task_id: str = Query(..., description="Task ID from upload")):
    record = await task_manager.get_task(task_id)
    if record is None:
        return JSONResponse(
            status_code=404,
            content={"code": 2001, "msg": "Task ID not found", "data": None},
        )
    if record.status == TaskStatus.PENDING:
        return JSONResponse(
            status_code=200,
            content={"code": 2002, "msg": "Still parsing", "data": None},
        )
    if record.raw_text is not None:
        return JSONResponse(
            status_code=200,
            content={
                "code": 0,
                "msg": "success",
                "data": {
                    "task_id": task_id,
                    "parse_status": record.status.value,
                    "raw_text": record.raw_text,
                },
            },
        )
    return JSONResponse(
        status_code=404,
        content={"code": 2001, "msg": "Raw text not available", "data": None},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
