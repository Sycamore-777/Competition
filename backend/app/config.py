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

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
