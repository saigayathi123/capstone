"""SQLAlchemy ORM models for all 7 PostgreSQL pipeline tables."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class SourceData(Base):
    """Raw/staged customer records ingested from CSV files before incremental ETL."""

    __tablename__ = "source_data"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_file: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    dataset_name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    customer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    segment: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    total_spend_raw: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    updated_at_raw: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    source_updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    processed_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING", index=True
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )


class TargetData(Base):
    """Cleaned, validated, and deduplicated customer records loaded via PostgreSQL UPSERT."""

    __tablename__ = "target_data"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    segment: Mapped[str] = mapped_column(String(64), nullable=False)
    total_spend: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    source_file: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class PipelineCheckpoint(Base):
    """Stores last watermark, source record ID, and batch offset for crash-safe resumption."""

    __tablename__ = "pipeline_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pipeline_name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    last_watermark: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_source_id: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_customer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    batch_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_records_committed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="IDLE")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class PipelineExecutionLog(Base):
    """Execution history and metrics for every incremental, full, or recovery pipeline run."""

    __tablename__ = "pipeline_execution_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    pipeline_name: Mapped[str] = mapped_column(String(100), nullable=False, default="customer_incremental_pipeline")
    source_file: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    execution_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="INCREMENTAL")
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    records_extracted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_transformed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_loaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_removed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    watermark_before: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    watermark_after: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    details_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class FailureLog(Base):
    """Automated failure detection records for DB errors, bad data, and interrupted runs."""

    __tablename__ = "failure_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    failure_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="HIGH")
    component: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    stack_trace: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    recovery_attempts: Mapped[list["RecoveryHistory"]] = relationship(
        "RecoveryHistory", back_populates="failure_log"
    )


class RecoveryHistory(Base):
    """Audit log of self-healing retry attempts, backoff intervals, and checkpoint recoveries."""

    __tablename__ = "recovery_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    failure_log_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("failure_logs.id", ondelete="SET NULL"), nullable=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    backoff_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recovery_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    checkpoint_source_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    checkpoint_watermark: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    failure_log: Mapped[Optional["FailureLog"]] = relationship(
        "FailureLog", back_populates="recovery_attempts"
    )


class DeadLetterRecord(Base):
    """Quarantined records that failed schema/business validation during transformation."""

    __tablename__ = "dead_letter_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source_record_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("source_data.id", ondelete="SET NULL"), nullable=True
    )
    source_file: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    customer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    validation_errors: Mapped[str] = mapped_column(Text, nullable=False)
    reprocessed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quarantined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
