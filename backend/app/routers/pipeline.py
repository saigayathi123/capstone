"""API endpoints for triggering incremental/full ETL runs and inspecting checkpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import PipelineExecutionLog
from app.pipeline.checkpoint import (
    DEFAULT_PIPELINE_NAME,
    get_or_create_checkpoint,
    reset_checkpoint,
)
from app.pipeline.orchestrator import run_incremental_pipeline
from app.schemas import (
    CheckpointResetRequest,
    PipelineCheckpointRead,
    PipelineRunRequest,
    PipelineRunRead,
)

router = APIRouter(prefix="/api/pipeline", tags=["ETL Pipeline"])


@router.post("/run", response_model=PipelineRunRead)
def trigger_pipeline_run(
    payload: PipelineRunRequest = PipelineRunRequest(),
    db: Session = Depends(get_db),
):
    """Trigger an incremental or full ETL run across staged source_data."""
    try:
        log = run_incremental_pipeline(
            db=db,
            mode=payload.mode,
            source_file=payload.source_file,
            batch_size=payload.batch_size,
        )
        return PipelineRunRead.model_validate(log)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Pipeline execution failed: {exc}",
        ) from exc


@router.get("/runs", response_model=list[PipelineRunRead])
def list_pipeline_runs(
    limit: int = Query(default=25, ge=1, le=200),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    """List recent pipeline execution runs from pipeline_execution_logs."""
    query = db.query(PipelineExecutionLog)
    if status_filter:
        query = query.filter(PipelineExecutionLog.status == status_filter.upper())
    runs = query.order_by(PipelineExecutionLog.id.desc()).limit(limit).all()
    return [PipelineRunRead.model_validate(r) for r in runs]


@router.get("/checkpoint", response_model=PipelineCheckpointRead)
def get_pipeline_checkpoint(db: Session = Depends(get_db)):
    """Return the current incremental watermark and offset checkpoint."""
    checkpoint = get_or_create_checkpoint(db, DEFAULT_PIPELINE_NAME)
    return PipelineCheckpointRead.model_validate(checkpoint)


@router.post("/checkpoint/reset", response_model=PipelineCheckpointRead)
def reset_pipeline_checkpoint(
    payload: CheckpointResetRequest = CheckpointResetRequest(),
    db: Session = Depends(get_db),
):
    """Reset the pipeline watermark checkpoint (and optionally re-queue source_data rows)."""
    checkpoint = reset_checkpoint(
        db=db,
        pipeline_name=DEFAULT_PIPELINE_NAME,
        reset_source_status=payload.reset_source_status,
    )
    return PipelineCheckpointRead.model_validate(checkpoint)
