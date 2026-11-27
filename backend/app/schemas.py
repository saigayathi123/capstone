"""Pydantic schemas for CSV uploads, dataset previews, and database inspection APIs."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class SourceDataRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_file: str
    dataset_name: str
    row_number: int
    customer_id: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    country: Optional[str] = None
    segment: Optional[str] = None
    total_spend_raw: Optional[str] = None
    status: Optional[str] = None
    updated_at_raw: Optional[str] = None
    source_updated_at: Optional[datetime] = None
    processed_status: str
    ingested_at: datetime


class TargetDataRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: str
    full_name: str
    email: str
    phone: Optional[str] = None
    country: str
    segment: str
    total_spend: Decimal
    status: str
    source_file: Optional[str] = None
    source_updated_at: datetime
    created_at: datetime
    updated_at: datetime


class DatasetSummary(BaseModel):
    source_file: str
    dataset_name: str
    total_rows: int
    pending_rows: int
    processed_rows: int
    quarantined_rows: int
    failed_rows: int
    latest_ingested_at: Optional[datetime] = None


class SampleFileInfo(BaseModel):
    filename: str
    size_bytes: int
    row_count: int
    columns: list[str]


class UploadResponse(BaseModel):
    message: str
    source_file: str
    dataset_name: str
    rows_ingested: int
    columns: list[str]
    preview: list[SourceDataRead]


class PreviewResponse(BaseModel):
    source_file: Optional[str] = None
    total_rows: int
    limit: int
    offset: int
    columns: list[str]
    records: list[SourceDataRead]


class TableRowCounts(BaseModel):
    source_data: int
    target_data: int
    pipeline_checkpoints: int
    pipeline_execution_logs: int
    failure_logs: int
    recovery_history: int
    dead_letter_records: int


class DatabaseStatusResponse(BaseModel):
    connected: bool
    dialect: str
    detail: str
    tables: TableRowCounts


class TableInspectResponse(BaseModel):
    table_name: str
    total_rows: int
    limit: int
    offset: int
    rows: list[dict[str, Any]]


class PipelineRunRequest(BaseModel):
    mode: str = "INCREMENTAL"
    source_file: Optional[str] = None
    batch_size: Optional[int] = None


class CheckpointResetRequest(BaseModel):
    reset_source_status: bool = False


class PipelineCheckpointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pipeline_name: str
    last_watermark: Optional[datetime] = None
    last_source_id: int
    last_customer_id: Optional[str] = None
    last_run_id: Optional[str] = None
    batch_offset: int
    total_records_committed: int
    status: str
    updated_at: datetime


class PipelineRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    pipeline_name: str
    source_file: Optional[str] = None
    execution_mode: str
    status: str
    records_extracted: int
    records_transformed: int
    records_loaded: int
    records_failed: int
    duplicates_removed: int
    watermark_before: Optional[datetime] = None
    watermark_after: Optional[datetime] = None
    retry_count: int
    message: Optional[str] = None
    details_json: Optional[dict[str, Any]] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: Optional[float] = None


class FailureLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: Optional[str] = None
    failure_type: str
    severity: str
    component: str
    error_message: str
    stack_trace: Optional[str] = None
    is_simulated: bool
    resolved: bool
    detected_at: datetime
    resolved_at: Optional[datetime] = None


class RecoveryHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    failure_log_id: Optional[int] = None
    attempt_number: int
    max_attempts: int
    backoff_seconds: float
    recovery_strategy: str
    checkpoint_source_id: Optional[int] = None
    checkpoint_watermark: Optional[datetime] = None
    status: str
    details: Optional[str] = None
    created_at: datetime


class SimulateFailureRequest(BaseModel):
    failure_mode: str = "db_connection"
    affected_records: int = 3
    trigger_recovery: bool = True
    max_retries: int = 3


class SimulateFailureResponse(BaseModel):
    run_id: str
    failure_mode: str
    failure_log_id: int
    failure_type: str
    severity: str
    is_simulated: bool
    trigger_recovery: bool
    affected_records: int
    recovery_steps: list[dict[str, Any]]
    final_status: str
    simulated_at: str
