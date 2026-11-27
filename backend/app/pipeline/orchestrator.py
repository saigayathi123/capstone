"""End-to-end incremental ETL orchestrator coordinating extraction, transform, UPSERT, and checkpoints."""

from datetime import datetime, timezone
import time
from typing import Callable, Optional
import uuid

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import PipelineExecutionLog
from app.pipeline.checkpoint import (
    DEFAULT_PIPELINE_NAME,
    commit_batch_checkpoint,
    finalize_checkpoint,
    get_or_create_checkpoint,
    mark_checkpoint_running,
)
from app.pipeline.extractor import ensure_utc, extract_incremental_records
from app.pipeline.loader import quarantine_invalid_records, upsert_target_batch
from app.pipeline.transformer import transform_and_validate


def run_incremental_pipeline(
    db: Session,
    *,
    mode: str = "INCREMENTAL",
    source_file: Optional[str] = None,
    batch_size: Optional[int] = None,
    pipeline_name: str = DEFAULT_PIPELINE_NAME,
    batch_hook: Optional[Callable[[int, int], None]] = None,
) -> PipelineExecutionLog:
    """Execute one incremental or full ETL run with batch UPSERTs and transactional checkpoints."""
    settings = get_settings()
    resolved_batch_size = max(1, batch_size or settings.pipeline_batch_size)
    normalized_mode = mode.upper()
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    started_monotonic = time.perf_counter()

    checkpoint = get_or_create_checkpoint(db, pipeline_name)
    watermark_before = ensure_utc(checkpoint.last_watermark)

    exec_log = PipelineExecutionLog(
        run_id=run_id,
        pipeline_name=pipeline_name,
        source_file=source_file,
        execution_mode=normalized_mode,
        status="RUNNING",
        watermark_before=watermark_before,
        watermark_after=watermark_before,
        started_at=datetime.now(timezone.utc),
    )
    db.add(exec_log)
    db.commit()
    db.refresh(exec_log)

    mark_checkpoint_running(db, checkpoint, run_id)

    try:
        extracted_rows = extract_incremental_records(
            db=db,
            checkpoint=checkpoint,
            mode=normalized_mode,
            source_file=source_file,
        )
        exec_log.records_extracted = len(extracted_rows)

        if not extracted_rows:
            exec_log.status = "SUCCESS"
            exec_log.message = "No new or modified records found past current watermark."
            exec_log.completed_at = datetime.now(timezone.utc)
            exec_log.duration_ms = round((time.perf_counter() - started_monotonic) * 1000, 2)
            finalize_checkpoint(db, checkpoint, status="IDLE")
            db.commit()
            db.refresh(exec_log)
            return exec_log

        transform_result = transform_and_validate(extracted_rows)
        exec_log.records_transformed = len(transform_result.valid_records)
        exec_log.duplicates_removed = transform_result.duplicates_removed

        quarantined_count = quarantine_invalid_records(
            db=db,
            run_id=run_id,
            invalid_records=transform_result.invalid_records,
        )
        exec_log.records_failed = quarantined_count
        db.commit()

        valid_records = transform_result.valid_records
        total_loaded = 0
        total_batches = (len(valid_records) + resolved_batch_size - 1) // resolved_batch_size

        for batch_idx in range(total_batches):
            if batch_hook is not None:
                batch_hook(batch_idx + 1, total_batches)

            start = batch_idx * resolved_batch_size
            end = start + resolved_batch_size
            batch = valid_records[start:end]

            loaded_in_batch = upsert_target_batch(db, batch)
            total_loaded += loaded_in_batch

            last_rec = batch[-1]
            batch_source_ids: list[int] = []
            for rec in batch:
                batch_source_ids.extend(rec.get("related_source_ids") or [rec["source_record_id"]])

            # Advance watermark monotonically (never move backward)
            candidate_wm = ensure_utc(last_rec["source_updated_at"])
            current_wm = ensure_utc(checkpoint.last_watermark)
            next_wm = (
                candidate_wm
                if current_wm is None or (candidate_wm and candidate_wm >= current_wm)
                else current_wm
            )

            commit_batch_checkpoint(
                db=db,
                checkpoint=checkpoint,
                last_watermark=next_wm,
                last_source_id=max(checkpoint.last_source_id or 0, max(batch_source_ids)),
                last_customer_id=last_rec["customer_id"],
                batch_offset=batch_idx + 1,
                committed_delta=loaded_in_batch,
                source_ids_processed=batch_source_ids,
                run_id=run_id,
            )

        exec_log.records_loaded = total_loaded
        exec_log.watermark_after = ensure_utc(checkpoint.last_watermark)
        exec_log.status = "PARTIAL_SUCCESS" if quarantined_count > 0 else "SUCCESS"
        exec_log.message = (
            f"Processed {len(extracted_rows)} extracted rows: "
            f"{total_loaded} upserted, {transform_result.duplicates_removed} duplicates removed, "
            f"{quarantined_count} quarantined."
        )
        exec_log.details_json = {
            "batch_size": resolved_batch_size,
            "total_batches": total_batches,
            "quarantined_customer_ids": [r.get("customer_id") for r in transform_result.invalid_records],
        }
        exec_log.completed_at = datetime.now(timezone.utc)
        exec_log.duration_ms = round((time.perf_counter() - started_monotonic) * 1000, 2)

        finalize_checkpoint(db, checkpoint, status="IDLE")
        db.commit()
        db.refresh(exec_log)
        return exec_log

    except Exception as exc:
        db.rollback()
        checkpoint = get_or_create_checkpoint(db, pipeline_name)
        finalize_checkpoint(db, checkpoint, status="FAILED")
        exec_log = db.query(PipelineExecutionLog).filter(PipelineExecutionLog.run_id == run_id).first()
        if exec_log is not None:
            exec_log.status = "FAILED"
            exec_log.message = f"Pipeline run failed: {exc}"
            exec_log.watermark_after = ensure_utc(checkpoint.last_watermark)
            exec_log.completed_at = datetime.now(timezone.utc)
            exec_log.duration_ms = round((time.perf_counter() - started_monotonic) * 1000, 2)
            db.commit()
            db.refresh(exec_log)
        raise
