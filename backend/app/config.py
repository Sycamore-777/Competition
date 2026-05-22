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
    ORCHESTRATION_MODE: str = "agent"
    LLM_PROVIDER: str = "doubao"
    LLM_BASE_URL: str = "https://ark.cn-beijing.volces.com/api/v3"
    LLM_API_KEY_ENV: str = "ARK_API_KEY"
    LLM_MODEL: str = "ep-20260224142333-b8wg5"
    LLM_API_STYLE: str = "chat_completions"
    LLM_REASONING_EFFORT: str = "minimal"
    LLM_MAX_TOKENS: int = 800
    LLM_TIMEOUT_SECONDS: float = 120.0
    LLM_PLAN_REQUIRED: bool = False
    SILICONFLOW_API_KEY: str | None = None
    ARK_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None
    OPENAI_BASE_URL: str | None = None
    COLLAB_API_BASE_URL: str = "http://127.0.0.1:8000/internal"
    DISPOSAL_PLUGIN_BASE_URL: str | None = None
    DISPOSAL_PLUGIN_TIMEOUT_SECONDS: float = 300.0
    CDM_APP_BASE_URL: str | None = None
    CDM_APP_TIMEOUT_SECONDS: float = 120.0
    CDM_APP_POLL_INTERVAL_SECONDS: float = 1.0
    CDM_APP_QUERY_TIMEOUT_SECONDS: float = 60.0

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
