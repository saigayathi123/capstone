"""Tests for incremental ETL extraction, Pandas transformation, deduplication, UPSERT, and checkpoints."""

from decimal import Decimal

import pytest

from app.config import SAMPLES_DIR
from app.models import DeadLetterRecord, PipelineCheckpoint, SourceData, TargetData
from app.pipeline.orchestrator import run_incremental_pipeline
from app.services.csv_service import parse_csv_bytes, stage_dataframe_to_source


def _stage_sample(db, filename: str):
    path = SAMPLES_DIR / filename
    df = parse_csv_bytes(path.read_bytes(), filename)
    return stage_dataframe_to_source(db=db, df=df, source_file=filename, dataset_name=path.stem)


def test_initial_load_cleaning_and_incremental_noop(db_session):
    session, _ = db_session
    _stage_sample(session, "customers_batch_1_initial.csv")

    run1 = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=10)
    assert run1.status == "SUCCESS"
    assert run1.records_extracted == 20
    assert run1.records_loaded == 20
    assert run1.records_failed == 0
    assert run1.duplicates_removed == 0

    alice = session.query(TargetData).filter(TargetData.customer_id == "CUST-1001").first()
    assert alice is not None
    assert alice.full_name == "Alice Johnson"
    assert alice.email == "alice.johnson@example.com"
    assert alice.country == "United States"
    assert alice.total_spend == Decimal("4250.50")

    carla = session.query(TargetData).filter(TargetData.customer_id == "CUST-1003").first()
    assert carla.country == "United Kingdom"

    checkpoint = session.query(PipelineCheckpoint).first()
    assert checkpoint.total_records_committed == 20
    assert checkpoint.last_watermark is not None
    assert session.query(SourceData).filter(SourceData.processed_status == "PROCESSED").count() == 20

    # Re-running incremental ETL with no new data must extract 0 records
    run2 = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=10)
    assert run2.status == "SUCCESS"
    assert run2.records_extracted == 0
    assert run2.records_loaded == 0


def test_incremental_updates_deduplication_and_dirty_quarantine(db_session):
    session, _ = db_session
    _stage_sample(session, "customers_batch_1_initial.csv")
    run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=10)

    # Stage incremental batch containing 2 updates + 8 new customers + 2 duplicates
    _stage_sample(session, "customers_batch_2_incremental.csv")
    run_inc = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=5)
    assert run_inc.status == "SUCCESS"
    assert run_inc.records_extracted == 12
    assert run_inc.duplicates_removed == 2
    assert run_inc.records_loaded == 10
    assert session.query(TargetData).count() == 28

    # Verify UPSERT updated existing customer CUST-1002 and kept latest duplicate for CUST-1021
    bob = session.query(TargetData).filter(TargetData.customer_id == "CUST-1002").first()
    assert bob.total_spend == Decimal("5420.00")
    assert bob.segment == "Enterprise"
    assert bob.country == "United States"

    uma = session.query(TargetData).filter(TargetData.customer_id == "CUST-1021").first()
    assert uma.total_spend == Decimal("9350.00")

    # Stage dirty batch with 4 valid rows and 4 invalid rows
    _stage_sample(session, "customers_batch_3_dirty.csv")
    run_dirty = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=5)
    assert run_dirty.status == "PARTIAL_SUCCESS"
    assert run_dirty.records_extracted == 8
    assert run_dirty.records_loaded == 4
    assert run_dirty.records_failed == 4
    assert session.query(TargetData).count() == 32

    dlq_rows = session.query(DeadLetterRecord).all()
    assert len(dlq_rows) == 4
    dlq_by_cid = {row.customer_id: row.validation_errors for row in dlq_rows}
    assert "Invalid email format" in dlq_by_cid["CUST-1030"]
    assert "Negative total_spend" in dlq_by_cid["CUST-1031"]
    assert "Missing full_name" in dlq_by_cid["CUST-1032"]
    assert "Invalid updated_at timestamp" in dlq_by_cid["CUST-1034"]


def test_transactional_checkpoint_resume_after_interruption(db_session):
    session, _ = db_session
    _stage_sample(session, "customers_batch_1_initial.csv")

    def fail_on_batch_three(batch_num: int, total_batches: int):
        if batch_num == 3:
            raise RuntimeError("Simulated mid-stream interruption on batch 3")

    with pytest.raises(RuntimeError, match="Simulated mid-stream interruption"):
        run_incremental_pipeline(
            session,
            mode="INCREMENTAL",
            batch_size=5,
            batch_hook=fail_on_batch_three,
        )

    # Batches 1 and 2 (10 rows) were committed transactionally before batch 3 failed
    assert session.query(TargetData).count() == 10
    assert session.query(SourceData).filter(SourceData.processed_status == "PROCESSED").count() == 10
    assert session.query(SourceData).filter(SourceData.processed_status == "PENDING").count() == 10

    checkpoint = session.query(PipelineCheckpoint).first()
    assert checkpoint.total_records_committed == 10
    assert checkpoint.status == "FAILED"

    # Resume incrementally without re-loading the first 10 rows
    resumed = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=5)
    assert resumed.status == "SUCCESS"
    assert resumed.records_extracted == 10
    assert resumed.records_loaded == 10
    assert session.query(TargetData).count() == 20


def test_pipeline_api_endpoints_end_to_end(client):
    assert client.post("/api/sources/load-sample/customers_batch_1_initial.csv").status_code == 201

    run_res = client.post("/api/pipeline/run", json={"mode": "INCREMENTAL", "batch_size": 10})
    assert run_res.status_code == 200
    assert run_res.json()["records_loaded"] == 20
    assert run_res.json()["status"] == "SUCCESS"

    assert client.post("/api/sources/load-sample/customers_batch_2_incremental.csv").status_code == 201
    inc_res = client.post("/api/pipeline/run", json={"mode": "INCREMENTAL", "batch_size": 10})
    assert inc_res.status_code == 200
    assert inc_res.json()["records_extracted"] == 12
    assert inc_res.json()["duplicates_removed"] == 2
    assert inc_res.json()["records_loaded"] == 10

    cp_res = client.get("/api/pipeline/checkpoint")
    assert cp_res.status_code == 200
    assert cp_res.json()["total_records_committed"] == 30

    runs_res = client.get("/api/pipeline/runs?limit=10")
    assert runs_res.status_code == 200
    assert len(runs_res.json()) == 2

    reset_res = client.post("/api/pipeline/checkpoint/reset", json={"reset_source_status": True})
    assert reset_res.status_code == 200
    assert reset_res.json()["total_records_committed"] == 0
    assert reset_res.json()["last_source_id"] == 0
