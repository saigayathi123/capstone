"""Incremental data extractor using timestamps, watermarks, and source record IDs."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models import PipelineCheckpoint, SourceData


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize naive or aware datetimes to UTC for reliable watermark comparisons."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def extract_incremental_records(
    db: Session,
    checkpoint: PipelineCheckpoint,
    mode: str = "INCREMENTAL",
    source_file: Optional[str] = None,
) -> list[SourceData]:
    """Extract only newly inserted or updated records past the last committed watermark.

    In INCREMENTAL mode:
    - Selects PENDING or previously FAILED source_data rows.
    - If a watermark exists, includes rows with source_updated_at > last_watermark,
      tie-breaker rows at source_updated_at == last_watermark with id > last_source_id,
      or unparseable-timestamp rows (source_updated_at IS NULL) with id > last_source_id
      so invalid rows are still caught and quarantined.
    In FULL mode:
    - Extracts all rows (optionally filtered by source_file) ordered deterministically.
    """
    query = db.query(SourceData)
    if source_file:
        query = query.filter(SourceData.source_file == source_file)

    normalized_mode = mode.upper()
    if normalized_mode == "INCREMENTAL":
        query = query.filter(SourceData.processed_status.in_(["PENDING", "FAILED"]))
        watermark = ensure_utc(checkpoint.last_watermark)
        if watermark is not None:
            last_id = checkpoint.last_source_id or 0
            # Compare against naive UTC in SQLite or tz-aware UTC in PostgreSQL cleanly
            dialect_name = db.bind.dialect.name if db.bind else "postgresql"
            cmp_watermark = watermark.replace(tzinfo=None) if dialect_name == "sqlite" else watermark
            query = query.filter(
                or_(
                    SourceData.source_updated_at > cmp_watermark,
                    and_(
                        SourceData.source_updated_at == cmp_watermark,
                        SourceData.id > last_id,
                    ),
                    and_(
                        SourceData.source_updated_at.is_(None),
                        SourceData.id > last_id,
                    ),
                )
            )

    rows = query.order_by(SourceData.source_updated_at.asc(), SourceData.id.asc()).all()
    return rows
