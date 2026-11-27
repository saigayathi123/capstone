"""SQLAlchemy engine and session management configured for PostgreSQL."""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


settings = get_settings()


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy ORM models."""


def build_engine(database_url: str | None = None):
    url = database_url or settings.database_url
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    elif url.startswith("postgresql"):
        connect_args = {"connect_timeout": 3}
    else:
        connect_args = {}
    engine_kwargs: dict = {
        "pool_pre_ping": True,
        "echo": settings.db_echo,
        "connect_args": connect_args,
    }
    if not url.startswith("sqlite"):
        engine_kwargs["pool_size"] = settings.db_pool_size
        engine_kwargs["max_overflow"] = settings.db_max_overflow
    return create_engine(url, **engine_kwargs)


engine = build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Transactional session scope for pipeline and recovery jobs."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection() -> tuple[bool, str]:
    """Verify live PostgreSQL connectivity without raising on startup."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except Exception as exc:  # pragma: no cover - depends on external DB state
        return False, str(exc)


def init_db(target_engine=None) -> None:
    """Create all database tables and ensure default checkpoint metadata exists."""
    import app.models  # noqa: F401 - ensures ORM metadata is registered

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)

    local_session_factory = sessionmaker(autocommit=False, autoflush=False, bind=active_engine)
    with local_session_factory() as db:
        from app.models import PipelineCheckpoint

        existing = (
            db.query(PipelineCheckpoint)
            .filter(PipelineCheckpoint.pipeline_name == "customer_incremental_pipeline")
            .first()
        )
        if existing is None:
            db.add(
                PipelineCheckpoint(
                    pipeline_name="customer_incremental_pipeline",
                    last_source_id=0,
                    batch_offset=0,
                    total_records_committed=0,
                    status="IDLE",
                )
            )
            db.commit()
