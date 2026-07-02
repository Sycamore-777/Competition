from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.internal import evaluation, extractor, parser, report, tasks, validator
from app.api.deps import verify_api_key
from app.api.v1 import tasks as v1_tasks
from app.config import settings
from app.database import init_db
from app.utils.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up {}...", settings.PROJECT_NAME)
    init_db()
    logger.info("Database initialized.")
    yield
    logger.info("Shutting down...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# External API
app.include_router(
    v1_tasks.router,
    prefix=settings.API_V1_PREFIX,
    tags=["Tasks"],
    dependencies=[Depends(verify_api_key)],
)

# Internal API (mock)
internal_dependencies = [Depends(verify_api_key)]
app.include_router(parser.router, prefix="/internal", tags=["Internal - Parser"], dependencies=internal_dependencies)
app.include_router(extractor.router, prefix="/internal", tags=["Internal - Extractor"], dependencies=internal_dependencies)
app.include_router(validator.router, prefix="/internal", tags=["Internal - Validator"], dependencies=internal_dependencies)
app.include_router(report.router, prefix="/internal", tags=["Internal - Report"], dependencies=internal_dependencies)
app.include_router(tasks.router, prefix="/internal", tags=["Internal - Agent Tasks"], dependencies=internal_dependencies)
app.include_router(evaluation.router, prefix="/internal", tags=["Internal - Evaluation Harness"], dependencies=internal_dependencies)


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": settings.PROJECT_NAME}
