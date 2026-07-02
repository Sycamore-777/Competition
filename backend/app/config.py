from pathlib import Path

from pydantic_settings import BaseSettings

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_DATA_DIR = _PROJECT_ROOT / "data"
_LOG_DIR = _PROJECT_ROOT / "logs"


class Settings(BaseSettings):
    PROJECT_NAME: str = "Collision Warning Document Analysis Agent"
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = f"sqlite:///{_DATA_DIR / 'collision_warning.db'}"
    DATA_DIR: Path = _DATA_DIR
    LOG_DIR: Path = _LOG_DIR
    API_KEY: str = "dev-api-key"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    ORCHESTRATION_MODE: str = "agent"
    OPENAI_API_KEY: str | None = None
    OPENAI_BASE_URL: str = "https://api.siliconflow.cn/v1"
    OPENAI_MODEL: str = "Qwen/Qwen3-8B"
    OPENAI_REASONING_EFFORT: str = ""
    OPENAI_MAX_TOKENS: int = 800
    OPENAI_TIMEOUT_SECONDS: float = 120.0
    AGENT_PLAN_REQUIRED: bool = False
    AGENT_SKILL_PACK_PATH: Path | None = None
    AGENT_SKILL_PROFILE_PATH: Path | None = None
    INTERNAL_API_BASE_URL: str = "http://127.0.0.1:9000"
    COLLAB_API_BASE_URL: str = "http://127.0.0.1:9000/internal"
    DISPOSAL_PLUGIN_BASE_URL: str | None = None
    DISPOSAL_PLUGIN_TIMEOUT_SECONDS: float = 300.0
    CDM_APP_BASE_URL: str | None = None
    CDM_APP_TIMEOUT_SECONDS: float = 120.0
    CDM_APP_POLL_INTERVAL_SECONDS: float = 1.0
    CDM_APP_QUERY_TIMEOUT_SECONDS: float = 60.0

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
