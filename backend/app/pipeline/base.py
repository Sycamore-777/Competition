from abc import ABC, abstractmethod
from typing import Any


class PipelineStep(ABC):
    step_name: str

    @abstractmethod
    async def execute(self, task_id: str, context: dict[str, Any]) -> dict[str, Any]:
        """Execute this pipeline step. Returns updated context."""
        ...
