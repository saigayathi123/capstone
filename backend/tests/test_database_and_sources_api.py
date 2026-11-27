"""Tests for the 7 PostgreSQL/ORM tables, CSV upload, data preview, and database APIs."""

from decimal import Decimal
from datetime import datetime, timezone

from sqlalchemy import inspect

from app.models import (
    DeadLetterRecord,
    FailureLog,
    PipelineCheckpoint,
    PipelineExecutionLog,
    RecoveryHistory,
    SourceData,
    TargetData,
)


EXPECTED_TABLES = {
    "source_data",
    "target_data",
    "pipeline_checkpoints",
    "pipeline_execution_logs",
    "failure_logs",
    "recovery_history",
    "dead_letter_records",
}


def test_all_seven_tables_and_default_checkpoint_exist(db_session):
    session, test_engine = db_session
    inspector = inspect(test_engine)
    created_tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(created_tables)

    checkpoint = (
        session.query(PipelineCheckpoint)
        .filter(PipelineCheckpoint.pipeline_name == "customer_incremental_pipeline")
        .first()
    )
    assert checkpoint is not None
    assert checkpoint.status == "IDLE"
    assert checkpoint.last_source_id == 0


def test_root_and_db_init_and_status_endpoints(client):
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "initialized"

    init_res = client.post("/api/db/init")
    assert init_res.status_code == 200
    init_body = init_res.json()
    assert init_body["status"] == "initialized"
    assert set(init_body["tables"]) == EXPECTED_TABLES


def test_sample_datasets_listing_and_loading(client):
    samples_res = client.get("/api/sources/samples")
    assert samples_res.status_code == 200
    samples = samples_res.json()
    filenames = {s["filename"] for s in samples}
    assert "customers_batch_1_initial.csv" in filenames
    assert "customers_batch_2_incremental.csv" in filenames
    assert "customers_batch_3_dirty.csv" in filenames

    load_res = client.post("/api/sources/load-sample/customers_batch_1_initial.csv")
    assert load_res.status_code == 201
    body = load_res.json()
    assert body["rows_ingested"] == 20
    assert body["source_file"] == "customers_batch_1_initial.csv"
    assert len(body["preview"]) == 20

    dirty_res = client.post("/api/sources/load-sample/customers_batch_3_dirty.csv")
    assert dirty_res.status_code == 201
    assert dirty_res.json()["rows_ingested"] == 8

    missing_res = client.post("/api/sources/load-sample/does_not_exist.csv")
    assert missing_res.status_code == 404


def test_csv_upload_preview_datasets_and_delete(client):
    csv_content = (
        "customer_id,full_name,email,phone,country,segment,total_spend,status,updated_at\n"
        "CUST-9001,Test User One,one@example.com,555-0001,USA,SMB,125.50,active,2026-11-25T10:00:00Z\n"
        "CUST-9002,Test User Two,two@example.com,555-0002,India,Enterprise,980.00,active,2026-11-25T10:05:00Z\n"
    ).encode("utf-8")

    upload_res = client.post(
        "/api/sources/upload?dataset_name=pytest_batch",
        files={"file": ("pytest_customers.csv", csv_content, "text/csv")},
    )
    assert upload_res.status_code == 201
    upload_data = upload_res.json()
    assert upload_data["rows_ingested"] == 2
    assert upload_data["dataset_name"] == "pytest_batch"

    datasets_res = client.get("/api/sources/datasets")
    assert datasets_res.status_code == 200
    datasets = datasets_res.json()
    assert any(d["source_file"] == "pytest_customers.csv" and d["pending_rows"] == 2 for d in datasets)

    preview_res = client.get("/api/sources/preview?source_file=pytest_customers.csv&limit=1&offset=1")
    assert preview_res.status_code == 200
    preview_data = preview_res.json()
    assert preview_data["total_rows"] == 2
    assert len(preview_data["records"]) == 1
    assert preview_data["records"][0]["customer_id"] == "CUST-9002"

    del_res = client.delete("/api/sources/datasets/pytest_customers.csv")
    assert del_res.status_code == 200
    assert del_res.json()["deleted_rows"] == 2

    del_missing = client.delete("/api/sources/datasets/pytest_customers.csv")
    assert del_missing.status_code == 404


def test_csv_upload_validation_errors(client):
    bad_ext = client.post(
        "/api/sources/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    empty_csv = client.post(
        "/api/sources/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_csv.status_code == 400

    bad_cols = client.post(
        "/api/sources/upload",
        files={"file": ("wrong.csv", b"col_a,col_b\n1,2\n", "text/csv")},
    )
    assert bad_cols.status_code == 400


def test_database_table_inspection_and_queries(client, db_session):
    session, _ = db_session
    now = datetime.now(timezone.utc)

    session.add(
        TargetData(
            customer_id="CUST-1001",
            full_name="Alice Johnson",
            email="alice.johnson@example.com",
            phone="+1-555-0101",
            country="United States",
            segment="Enterprise",
            total_spend=Decimal("4250.50"),
            status="active",
            source_file="customers_batch_1_initial.csv",
            source_updated_at=now,
        )
    )
    session.add(
        PipelineExecutionLog(
            run_id="run-test-001",
            status="SUCCESS",
            records_extracted=1,
            records_loaded=1,
        )
    )
    failure = FailureLog(
        run_id="run-test-001",
        failure_type="DB_CONNECTION_ERROR",
        severity="HIGH",
        component="database",
        error_message="Simulated transient error",
        is_simulated=True,
        resolved=True,
    )
    session.add(failure)
    session.flush()

    session.add(
        RecoveryHistory(
            run_id="run-test-001",
            failure_log_id=failure.id,
            attempt_number=1,
            max_attempts=4,
            backoff_seconds=1.0,
            recovery_strategy="EXPONENTIAL_BACKOFF_RETRY",
            status="RECOVERED",
        )
    )
    session.add(
        DeadLetterRecord(
            run_id="run-test-001",
            source_file="customers_batch_3_dirty.csv",
            customer_id="CUST-1030",
            raw_payload={"customer_id": "CUST-1030", "email": "not-a-valid-email"},
            validation_errors="Invalid email format",
        )
    )
    session.commit()

    for table_name in EXPECTED_TABLES:
        res = client.get(f"/api/db/tables/{table_name}")
        assert res.status_code == 200
        assert res.json()["table_name"] == table_name

    bad_table = client.get("/api/db/tables/nonexistent")
    assert bad_table.status_code == 404

    target_res = client.get("/api/db/target-data?search=Alice")
    assert target_res.status_code == 200
    assert target_res.json()["total_rows"] == 1
    assert target_res.json()["records"][0]["customer_id"] == "CUST-1001"

    dlq_res = client.get("/api/db/dead-letter?reprocessed=false")
    assert dlq_res.status_code == 200
    assert dlq_res.json()["total_rows"] == 1
    assert dlq_res.json()["records"][0]["customer_id"] == "CUST-1030"
