"""FastAPI application entrypoint, lifespan DB initialization, and API router mounting."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import SAMPLES_DIR, UPLOADS_DIR, get_settings
from app.database import check_database_connection, init_db
from app.routers import database_api, pipeline, recovery, sources

logger = logging.getLogger("capstone.api")
settings = get_settings()

SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    connected, detail = check_database_connection()
    if connected:
        init_db()
        logger.info("Database schema verified successfully.")
    else:
        logger.warning("Database not ready at startup: %s", detail)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Backend API for incremental CSV ingestion, PostgreSQL UPSERT loading, "
        "checkpointing, automated failure detection, and self-healing recovery."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sources.router)
app.include_router(database_api.router)
app.include_router(pipeline.router)
app.include_router(recovery.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "project": settings.app_name,
        "version": settings.app_version,
        "status": "initialized",
        "docs_url": "/docs",
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    db_ok, db_detail = check_database_connection()
    return {
        "status": "healthy" if db_ok else "degraded",
        "api": "online",
        "database": {
            "dialect": "postgresql" if "postgresql" in settings.database_url else "other",
            "connected": db_ok,
            "detail": db_detail,
        },
    }
