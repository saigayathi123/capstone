"""Database inspection, schema initialization, and target/dead-letter query APIs."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import check_database_connection, get_db, init_db
from app.models import (
    DeadLetterRecord,
    FailureLog,
    PipelineCheckpoint,
    PipelineExecutionLog,
    RecoveryHistory,
    SourceData,
    TargetData,
)
from app.schemas import (
    DatabaseStatusResponse,
    TableInspectResponse,
    TableRowCounts,
    TargetDataRead,
)

router = APIRouter(prefix="/api/db", tags=["Database APIs"])
settings = get_settings()

TABLE_MODEL_MAP = {
    "source_data": SourceData,
    "target_data": TargetData,
    "pipeline_checkpoints": PipelineCheckpoint,
    "pipeline_execution_logs": PipelineExecutionLog,
    "failure_logs": FailureLog,
    "recovery_history": RecoveryHistory,
    "dead_letter_records": DeadLetterRecord,
}


def _serialize_model(instance: Any) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for col in instance.__table__.columns:
        val = getattr(instance, col.name)
        if isinstance(val, datetime):
            result[col.name] = val.isoformat()
        elif isinstance(val, Decimal):
            result[col.name] = float(val)
        else:
            result[col.name] = val
    return result


@router.get("/status", response_model=DatabaseStatusResponse)
def get_database_status(db: Session = Depends(get_db)):
    """Verify database connectivity and return live row counts for all 7 tables."""
    connected, detail = check_database_connection()
    dialect = "postgresql" if "postgresql" in settings.database_url else "sqlite"
    if not connected:
        return DatabaseStatusResponse(
            connected=False,
            dialect=dialect,
            detail=detail,
            tables=TableRowCounts(
                source_data=0,
                target_data=0,
                pipeline_checkpoints=0,
                pipeline_execution_logs=0,
                failure_logs=0,
                recovery_history=0,
                dead_letter_records=0,
            ),
        )

    counts = TableRowCounts(
        source_data=db.query(SourceData).count(),
        target_data=db.query(TargetData).count(),
        pipeline_checkpoints=db.query(PipelineCheckpoint).count(),
        pipeline_execution_logs=db.query(PipelineExecutionLog).count(),
        failure_logs=db.query(FailureLog).count(),
        recovery_history=db.query(RecoveryHistory).count(),
        dead_letter_records=db.query(DeadLetterRecord).count(),
    )
    return DatabaseStatusResponse(
        connected=True,
        dialect=db.bind.dialect.name if db.bind else dialect,
        detail=detail,
        tables=counts,
    )


@router.post("/init")
def initialize_database_schema(db: Session = Depends(get_db)):
    """Create all 7 database tables and default checkpoint row if not already present."""
    try:
        init_db(target_engine=db.get_bind())
        return {
            "status": "initialized",
            "tables": list(TABLE_MODEL_MAP.keys()),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database initialization failed: {exc}",
        ) from exc


@router.get("/tables/{table_name}", response_model=TableInspectResponse)
def inspect_table(
    table_name: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Inspect rows in any of the 7 pipeline database tables."""
    model = TABLE_MODEL_MAP.get(table_name)
    if model is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown table '{table_name}'. Valid tables: {list(TABLE_MODEL_MAP.keys())}",
        )

    total_rows = db.query(model).count()
    items = db.query(model).order_by(model.id.desc()).offset(offset).limit(limit).all()
    return TableInspectResponse(
        table_name=table_name,
        total_rows=total_rows,
        limit=limit,
        offset=offset,
        rows=[_serialize_model(item) for item in items],
    )


@router.get("/target-data")
def query_target_data(
    search: Optional[str] = Query(default=None),
    country: Optional[str] = Query(default=None),
    segment: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Search and paginate cleaned customer records in target_data."""
    query = db.query(TargetData)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                TargetData.customer_id.ilike(pattern),
                TargetData.full_name.ilike(pattern),
                TargetData.email.ilike(pattern),
            )
        )
    if country:
        query = query.filter(TargetData.country.ilike(country.strip()))
    if segment:
        query = query.filter(TargetData.segment.ilike(segment.strip()))

    total = query.count()
    rows = query.order_by(TargetData.source_updated_at.desc(), TargetData.id.desc()).offset(offset).limit(limit).all()
    return {
        "total_rows": total,
        "limit": limit,
        "offset": offset,
        "records": [TargetDataRead.model_validate(r) for r in rows],
    }


@router.get("/dead-letter")
def query_dead_letter_records(
    reprocessed: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List quarantined records stored in dead_letter_records."""
    query = db.query(DeadLetterRecord)
    if reprocessed is not None:
        query = query.filter(DeadLetterRecord.reprocessed == reprocessed)

    total = query.count()
    rows = query.order_by(DeadLetterRecord.id.desc()).offset(offset).limit(limit).all()
    return {
        "total_rows": total,
        "limit": limit,
        "offset": offset,
        "records": [_serialize_model(r) for r in rows],
    }
