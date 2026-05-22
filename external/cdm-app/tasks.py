import asyncio
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from mineru import extract_text_async
from extractor import extract_cdm_fields_with_meta


class TaskStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskRecord:
    def __init__(self, task_id: str, file_name: str, file_path: str):
        self.task_id = task_id
        self.file_name = file_name
        self.file_path = file_path
        self.status = TaskStatus.PENDING
        self.upload_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.cdm_data: Optional[dict] = None
        self.llm_usage: Optional[dict] = None
        self.extractor_source: Optional[str] = None
        self.raw_text: Optional[str] = None
        self.error_code: Optional[int] = None
        self.error_msg: Optional[str] = None

    def to_response(self) -> dict:
        base = {
            "task_id": self.task_id,
            "parse_status": self.status.value,
        }
        if self.status == TaskStatus.COMPLETED and self.cdm_data:
            base["cdm_clean"] = self.cdm_data
            base["llm_usage"] = self.llm_usage
            base["extractor_source"] = self.extractor_source
        if self.status == TaskStatus.FAILED:
            base["error_code"] = self.error_code
            base["error_msg"] = self.error_msg
        return base


class TaskManager:
    def __init__(self):
        self._tasks: dict[str, TaskRecord] = {}
        self._lock = asyncio.Lock()

    def _generate_task_id(self) -> str:
        now = datetime.now(timezone.utc)
        date_str = now.strftime("%Y%m%d")
        seq = str(len(self._tasks) + 1).zfill(3)
        return f"TASK-{date_str}-{seq}"

    async def create_task(self, file_name: str, file_path: str) -> TaskRecord:
        async with self._lock:
            task_id = self._generate_task_id()
            record = TaskRecord(task_id, file_name, file_path)
            self._tasks[task_id] = record
        return record

    async def get_task(self, task_id: str) -> Optional[TaskRecord]:
        async with self._lock:
            return self._tasks.get(task_id)

    async def mark_completed(
        self,
        task_id: str,
        cdm_data: dict,
        llm_usage: dict | None = None,
        extractor_source: str | None = None,
    ):
        async with self._lock:
            record = self._tasks.get(task_id)
            if record:
                record.status = TaskStatus.COMPLETED
                record.cdm_data = cdm_data
                record.llm_usage = llm_usage
                record.extractor_source = extractor_source

    async def mark_failed(self, task_id: str, error_code: int, error_msg: str):
        async with self._lock:
            record = self._tasks.get(task_id)
            if record:
                record.status = TaskStatus.FAILED
                record.error_code = error_code
                record.error_msg = error_msg

    async def process_task(self, record: TaskRecord):
        try:
            text = await extract_text_async(record.file_path)
            async with self._lock:
                record.raw_text = text
            extracted = extract_cdm_fields_with_meta(text)
            await self.mark_completed(
                record.task_id,
                extracted.get("cdm_clean") or {},
                extracted.get("llm_usage"),
                extracted.get("extractor_source") or ("llm" if extracted.get("llm_usage") else "regex"),
            )
        except Exception as e:
            await self.mark_failed(record.task_id, 2003, f"MinerU parse failed: {str(e)}")


task_manager = TaskManager()
