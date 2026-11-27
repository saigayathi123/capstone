"""Transactional checkpoint manager for incremental extraction and crash-safe resumption."""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models import PipelineCheckpoint, SourceData


DEFAULT_PIPELINE_NAME = "customer_incremental_pipeline"


def get_or_create_checkpoint(
    db: Session, pipeline_name: str = DEFAULT_PIPELINE_NAME
) -> PipelineCheckpoint:
    checkpoint = (
        db.query(PipelineCheckpoint)
        .filter(PipelineCheckpoint.pipeline_name == pipeline_name)
        .first()
    )
    if checkpoint is None:
        checkpoint = PipelineCheckpoint(
            pipeline_name=pipeline_name,
            last_source_id=0,
            batch_offset=0,
            total_records_committed=0,
            status="IDLE",
        )
        db.add(checkpoint)
        db.commit()
        db.refresh(checkpoint)
    return checkpoint


def mark_checkpoint_running(
    db: Session, checkpoint: PipelineCheckpoint, run_id: str
) -> PipelineCheckpoint:
    checkpoint.status = "RUNNING"
    checkpoint.last_run_id = run_id
    checkpoint.batch_offset = 0
    db.commit()
    db.refresh(checkpoint)
    return checkpoint


def commit_batch_checkpoint(
    db: Session,
    checkpoint: PipelineCheckpoint,
    *,
    last_watermark: datetime,
    last_source_id: int,
    last_customer_id: str,
    batch_offset: int,
    committed_delta: int,
    source_ids_processed: list[int],
    run_id: str,
) -> PipelineCheckpoint:
    """Atomically mark batch source rows as PROCESSED and advance checkpoint state."""
    if source_ids_processed:
        db.query(SourceData).filter(SourceData.id.in_(source_ids_processed)).update(
            {"processed_status": "PROCESSED"}, synchronize_session=False
        )

    checkpoint.last_watermark = last_watermark
    checkpoint.last_source_id = last_source_id
    checkpoint.last_customer_id = last_customer_id
    checkpoint.last_run_id = run_id
    checkpoint.batch_offset = batch_offset
    checkpoint.total_records_committed = (checkpoint.total_records_committed or 0) + committed_delta
    db.commit()
    db.refresh(checkpoint)
    return checkpoint


def finalize_checkpoint(
    db: Session,
    checkpoint: PipelineCheckpoint,
    status: str = "IDLE",
) -> PipelineCheckpoint:
    checkpoint.status = status
    checkpoint.batch_offset = 0
    db.commit()
    db.refresh(checkpoint)
    return checkpoint


def reset_checkpoint(
    db: Session,
    pipeline_name: str = DEFAULT_PIPELINE_NAME,
    reset_source_status: bool = False,
) -> PipelineCheckpoint:
    """Reset watermark and source offsets; optionally mark staged source_data back to PENDING."""
    checkpoint = get_or_create_checkpoint(db, pipeline_name)
    checkpoint.last_watermark = None
    checkpoint.last_source_id = 0
    checkpoint.last_customer_id = None
    checkpoint.last_run_id = None
    checkpoint.batch_offset = 0
    checkpoint.total_records_committed = 0
    checkpoint.status = "IDLE"

    if reset_source_status:
        db.query(SourceData).update({"processed_status": "PENDING"}, synchronize_session=False)

    db.commit()
    db.refresh(checkpoint)
    return checkpoint
