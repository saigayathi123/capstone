"""Incremental PostgreSQL UPSERT loader and dead-letter quarantine writer."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import DeadLetterRecord, SourceData, TargetData


def upsert_target_batch(db: Session, batch_records: list[dict[str, Any]]) -> int:
    """Perform idempotent batch UPSERT into target_data using ON CONFLICT (customer_id) DO UPDATE."""
    if not batch_records:
        return 0

    now_utc = datetime.now(timezone.utc)
    payloads = [
        {
            "customer_id": rec["customer_id"],
            "full_name": rec["full_name"],
            "email": rec["email"],
            "phone": rec["phone"],
            "country": rec["country"],
            "segment": rec["segment"],
            "total_spend": rec["total_spend"],
            "status": rec["status"],
            "source_file": rec["source_file"],
            "source_updated_at": rec["source_updated_at"],
            "updated_at": now_utc,
        }
        for rec in batch_records
    ]

    dialect_name = db.bind.dialect.name if db.bind else "postgresql"
    insert_fn = sqlite_insert if dialect_name == "sqlite" else pg_insert

    stmt = insert_fn(TargetData).values(payloads)
    upsert_stmt = stmt.on_conflict_do_update(
        index_elements=["customer_id"],
        set_={
            "full_name": stmt.excluded.full_name,
            "email": stmt.excluded.email,
            "phone": stmt.excluded.phone,
            "country": stmt.excluded.country,
            "segment": stmt.excluded.segment,
            "total_spend": stmt.excluded.total_spend,
            "status": stmt.excluded.status,
            "source_file": stmt.excluded.source_file,
            "source_updated_at": stmt.excluded.source_updated_at,
            "updated_at": now_utc,
        },
    )
    db.execute(upsert_stmt)
    return len(payloads)


def quarantine_invalid_records(
    db: Session,
    run_id: str,
    invalid_records: list[dict[str, Any]],
) -> int:
    """Persist invalid rows into dead_letter_records and mark source rows as QUARANTINED."""
    if not invalid_records:
        return 0

    source_ids: list[int] = []
    for item in invalid_records:
        source_id = item.get("source_record_id")
        if source_id is not None:
            source_ids.append(int(source_id))
        db.add(
            DeadLetterRecord(
                run_id=run_id,
                source_record_id=source_id,
                source_file=item.get("source_file"),
                customer_id=item.get("customer_id"),
                raw_payload=item.get("raw_payload") or {},
                validation_errors=item.get("validation_errors") or "Validation failed",
                reprocessed=False,
            )
        )

    if source_ids:
        db.query(SourceData).filter(SourceData.id.in_(source_ids)).update(
            {"processed_status": "QUARANTINED"}, synchronize_session=False
        )

    return len(invalid_records)
