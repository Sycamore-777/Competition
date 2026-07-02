import sys
import logging
from pathlib import Path

try:
    from loguru import logger
except ImportError:
    logger = logging.getLogger("collision-warning-agent")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s:%(funcName)s - %(message)s",
    )

from app.config import settings


def _stdout_sink():
    stream = sys.stdout
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    return stream


def setup_logger() -> None:
    if not hasattr(logger, "remove"):
        return

    log_dir = settings.LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)

    logger.remove()
    logger.add(
        _stdout_sink(),
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        level="INFO",
    )
    logger.add(
        log_dir / "app.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        serialize=True,
    )


setup_logger()
