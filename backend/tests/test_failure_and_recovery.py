"""Tests for failure classification, exponential backoff, checkpoint recovery, and simulation API."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from sqlalchemy.exc import DisconnectionError, OperationalError

from app.config import SAMPLES_DIR
from app.models import (
    DeadLetterRecord,
    FailureLog,
    PipelineCheckpoint,
    RecoveryHistory,
    TargetData,
)
from app.pipeline.checkpoint import get_or_create_checkpoint
from app.pipeline.failure_detector import (
    FailureType,
    FailureSeverity,
    classify_exception,
    record_failure,
)
from app.pipeline.orchestrator import run_incremental_pipeline
from app.pipeline.recovery_engine import compute_backoff, run_with_retry
from app.services.csv_service import parse_csv_bytes, stage_dataframe_to_source
from app.services.simulation_service import (
    SimulatedDatabaseConnectionError,
    SimulatedDataQualityError,
    SimulatedStreamInterruptionError,
    simulate_failure,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _stage(session, filename: str):
    path = SAMPLES_DIR / filename
    df = parse_csv_bytes(path.read_bytes(), filename)
    return stage_dataframe_to_source(db=session, df=df, source_file=filename, dataset_name=path.stem)


# ---------------------------------------------------------------------------
# Failure classifier unit tests
# ---------------------------------------------------------------------------

class TestFailureClassifier:
    def test_disconnection_error_is_transient(self):
        exc = DisconnectionError()
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.DB_CONNECTION_ERROR
        assert cls.severity == FailureSeverity.HIGH
        assert cls.is_transient is True
        assert cls.is_recoverable is True
        assert cls.component == "database"

    def test_operational_error_connection_refused(self):
        exc = OperationalError("conn", {}, Exception("connection refused"))
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.DB_CONNECTION_ERROR
        assert cls.is_transient is True

    def test_operational_error_timeout(self):
        # "timeout" is in the DB_TRANSIENT_PATTERNS regex, so it's classified
        # as DB_CONNECTION_ERROR (transient / recoverable), not DB_TIMEOUT.
        exc = OperationalError("conn", {}, Exception("statement timeout exceeded"))
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.DB_CONNECTION_ERROR
        assert cls.is_transient is True

    def test_operational_error_non_transient_maps_to_timeout(self):
        # An OperationalError whose message does NOT match transient patterns falls
        # through to the DB_TIMEOUT bucket (still transient in our model).
        exc = OperationalError("conn", {}, Exception("unknown operational error"))
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.DB_TIMEOUT
        assert cls.is_transient is True

    def test_value_error_csv(self):
        exc = ValueError("csv column mismatch")
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.INVALID_CSV
        assert cls.is_transient is False
        assert cls.is_recoverable is False

    def test_value_error_data(self):
        exc = ValueError("invalid numeric dtype")
        cls = classify_exception(exc)
        # "dtype" hits CSV branch
        assert cls.failure_type in (FailureType.INVALID_CSV, FailureType.DATA_VALIDATION)
        assert cls.is_transient is False

    def test_runtime_error_is_stream_interrupted(self):
        exc = RuntimeError("batch 3 killed")
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.STREAM_INTERRUPTED
        assert cls.is_transient is True
        assert cls.is_recoverable is True

    
    def test_simulated_db_error_classified_as_connection(self):
        exc = SimulatedDatabaseConnectionError("simulated DB outage")
        cls = classify_exception(exc)

        assert cls.failure_type == FailureType.DB_CONNECTION_ERROR
        assert cls.severity == FailureSeverity.HIGH
        assert cls.component == "database"
        assert cls.is_transient is True
        assert cls.is_recoverable is True

    def test_simulated_data_quality_error_is_non_recoverable(self):
        exc = SimulatedDataQualityError("invalid customer record")
        cls = classify_exception(exc)

        assert cls.failure_type == FailureType.DATA_VALIDATION
        assert cls.severity == FailureSeverity.MEDIUM
        assert cls.component == "transformer"
        assert cls.is_transient is False
        assert cls.is_recoverable is False

    def test_simulated_stream_error_classification(self):
        exc = SimulatedStreamInterruptionError("stream interrupted")
        cls = classify_exception(exc)

        assert cls.failure_type == FailureType.STREAM_INTERRUPTED
        assert cls.severity == FailureSeverity.HIGH
        assert cls.component == "orchestrator"
        assert cls.is_transient is True
        assert cls.is_recoverable is True

    def test_memory_error_is_not_recoverable(self):
        exc = MemoryError("OOM")
        cls = classify_exception(exc)
        assert cls.failure_type == FailureType.RESOURCE_EXHAUSTED
        assert cls.is_recoverable is False
        assert cls.severity == FailureSeverity.CRITICAL


# ---------------------------------------------------------------------------
# Backoff calculation
# ---------------------------------------------------------------------------

class TestExponentialBackoff:
    def test_no_jitter_doubles_each_attempt(self):
        base, cap = 1.0, 60.0
        values = [compute_backoff(a, base=base, cap=cap, jitter=False) for a in range(1, 6)]
        assert values == [1.0, 2.0, 4.0, 8.0, 16.0]

    def test_capped_at_max_backoff(self):
        for attempt in range(1, 10):
            val = compute_backoff(attempt, base=1.0, cap=4.0, jitter=False)
            assert val <= 4.0

    def test_jitter_within_bounds(self):
        for attempt in range(1, 8):
            val = compute_backoff(attempt, base=1.0, cap=16.0, jitter=True)
            assert 0 <= val <= 16.0


# ---------------------------------------------------------------------------
# Retry engine: success path and retry-then-succeed
# ---------------------------------------------------------------------------

class TestRetryEngine:
    def test_first_attempt_success(self, db_session):
        session, _ = db_session
        calls = {"n": 0}

        def succeeds():
            calls["n"] += 1
            return "ok"

        result = run_with_retry(
            session, succeeds,
            run_id=f"run-{uuid.uuid4().hex[:6]}",
            max_attempts=3,
            sleep_fn=lambda _: None,
        )
        assert result == "ok"
        assert calls["n"] == 1
        assert session.query(RecoveryHistory).count() == 0

    def test_retry_on_transient_error_then_succeed(self, db_session):
        session, _ = db_session
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] < 3:
                raise RuntimeError("transient failure")
            return "recovered"

        result = run_with_retry(
            session, flaky,
            run_id=f"run-{uuid.uuid4().hex[:6]}",
            max_attempts=4,
            sleep_fn=lambda _: None,
        )
        assert result == "recovered"
        assert attempts["n"] == 3
        # 2 RETRYING rows + 1 RECOVERED row
        histories = session.query(RecoveryHistory).all()
        statuses = [h.status for h in histories]
        assert "RETRYING" in statuses
        assert "RECOVERED" in statuses

    def test_non_recoverable_raises_immediately(self, db_session):
        session, _ = db_session

        def bad():
            raise MemoryError("OOM")

        with pytest.raises(MemoryError):
            run_with_retry(
                session, bad,
                run_id=f"run-{uuid.uuid4().hex[:6]}",
                max_attempts=5,
                sleep_fn=lambda _: None,
            )
        # Only 1 attempt before giving up
        assert session.query(FailureLog).count() == 1

    def test_max_attempts_exhausted_raises(self, db_session):
        session, _ = db_session

        def always_fails():
            raise RuntimeError("persistent transient error")

        with pytest.raises(RuntimeError):
            run_with_retry(
                session, always_fails,
                run_id=f"run-{uuid.uuid4().hex[:6]}",
                max_attempts=3,
                sleep_fn=lambda _: None,
            )
        # Expect 3 recovery history rows (3×RETRYING/EXHAUSTED)
        assert session.query(RecoveryHistory).count() == 3
        exhausted = session.query(RecoveryHistory).filter(RecoveryHistory.status == "EXHAUSTED").count()
        assert exhausted == 1


# ---------------------------------------------------------------------------
# Failure simulation service
# ---------------------------------------------------------------------------

class TestFailureSimulation:
    def test_db_connection_simulation(self, db_session):
        session, _ = db_session
        result = simulate_failure(session, "db_connection", affected_records=0, trigger_recovery=True, max_retries=3)
        assert result["failure_mode"] == "db_connection"
        assert result["is_simulated"] is True
        assert result["final_status"] == "RECOVERED"
        assert len(result["recovery_steps"]) == 3
        assert result["recovery_steps"][-1]["status"] == "RECOVERED"

        fl = session.get(FailureLog, result["failure_log_id"])
        assert fl is not None
        assert fl.is_simulated is True
        assert fl.resolved is True
        assert fl.failure_type == "DB_CONNECTION_ERROR"

        strategies = {
            step["strategy"]
            for step in result["recovery_steps"]
        }
        assert strategies == {"EXPONENTIAL_BACKOFF_RETRY"}

    
    def test_data_quality_simulation_creates_dead_letter(self, db_session):
        session, _ = db_session

        result = simulate_failure(
            session,
            "data_quality",
            affected_records=5,
            trigger_recovery=True,
            max_retries=3,
        )

        assert result["affected_records"] == 5
        assert result["final_status"] == "QUARANTINED"

        assert len(result["recovery_steps"]) == 1

        step = result["recovery_steps"][0]
        assert step["status"] == "QUARANTINED"
        assert step["strategy"] == "QUARANTINE_INVALID_RECORDS"
        assert step["backoff_seconds"] == 0

        dlq_count = (
            session.query(DeadLetterRecord)
            .filter(DeadLetterRecord.run_id == result["run_id"])
            .count()
        )
        assert dlq_count == 5

        fl = session.get(FailureLog, result["failure_log_id"])
        assert fl.failure_type == "DATA_VALIDATION"
        assert fl.resolved is True

        history = (
            session.query(RecoveryHistory)
            .filter(RecoveryHistory.run_id == result["run_id"])
            .all()
        )

        assert len(history) == 1
        assert history[0].recovery_strategy == "QUARANTINE_INVALID_RECORDS"
        assert history[0].status == "QUARANTINED"

    
    def test_stream_interrupt_simulation_uses_checkpoint_strategy(self, db_session):
        session, _ = db_session

        result = simulate_failure(
            session,
            "stream_interrupt",
            trigger_recovery=True,
            max_retries=3,
        )

        assert result["final_status"] == "RECOVERED"

        strategies = {
            step["strategy"]
            for step in result["recovery_steps"]
        }

        assert strategies == {"CHECKPOINT_RECOVERY"}

        fl = session.get(FailureLog, result["failure_log_id"])
        assert fl.failure_type == "STREAM_INTERRUPTED"
        assert fl.resolved is True

    def test_no_recovery_trigger(self, db_session):
        session, _ = db_session
        result = simulate_failure(session, "db_connection", trigger_recovery=False)
        assert result["final_status"] == "DETECTED"
        assert result["recovery_steps"] == []
        fl = session.get(FailureLog, result["failure_log_id"])
        assert fl.resolved is False

    def test_invalid_failure_mode_raises(self, db_session):
        session, _ = db_session
        with pytest.raises(ValueError, match="Unknown failure_mode"):
            simulate_failure(session, "nonexistent_mode")


# ---------------------------------------------------------------------------
# Checkpoint-based recovery after mid-stream interruption
# ---------------------------------------------------------------------------

class TestCheckpointRecovery:
    def test_pipeline_resumes_from_checkpoint_after_crash(self, db_session):
        session, _ = db_session
        _stage(session, "customers_batch_1_initial.csv")

        # First run: crash on batch 3 (after 10 rows committed in batches 1+2)
        crash_count = {"n": 0}

        def crash_on_batch_three(batch_num: int, _total: int):
            crash_count["n"] += 1
            if batch_num == 3:
                raise RuntimeError("mid-stream crash")

        with pytest.raises(RuntimeError):
            run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=5, batch_hook=crash_on_batch_three)

        assert session.query(TargetData).count() == 10
        cp = get_or_create_checkpoint(session)
        assert cp.total_records_committed == 10
        assert cp.status == "FAILED"

        # Resume: picks up from watermark and processes remaining 10 rows
        resume_run = run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=5)
        assert resume_run.status == "SUCCESS"
        assert resume_run.records_extracted == 10
        assert resume_run.records_loaded == 10
        assert session.query(TargetData).count() == 20

        cp2 = get_or_create_checkpoint(session)
        assert cp2.total_records_committed == 20
        assert cp2.status == "IDLE"

    def test_full_mode_reprocesses_all_rows(self, db_session):
        session, _ = db_session
        _stage(session, "customers_batch_1_initial.csv")
        run_incremental_pipeline(session, mode="INCREMENTAL", batch_size=20)

        # FULL mode must still produce 20 loaded rows idempotently
        full_run = run_incremental_pipeline(session, mode="FULL", batch_size=10)
        assert full_run.status in ("SUCCESS", "PARTIAL_SUCCESS")
        assert full_run.records_extracted == 20
        assert session.query(TargetData).count() == 20


# ---------------------------------------------------------------------------
# Recovery API endpoints
# ---------------------------------------------------------------------------

class TestRecoveryApiEndpoints:
    def test_simulate_via_api(self, client):
        expected_statuses = {
            "db_connection": "RECOVERED",
            "data_quality": "QUARANTINED",
            "stream_interrupt": "RECOVERED",
        }

        for mode, expected_status in expected_statuses.items():
            res = client.post(
                "/api/recovery/simulate",
                json={
                    "failure_mode": mode,
                    "affected_records": 2,
                    "trigger_recovery": True,
                    "max_retries": 3,
                },
            )

            assert res.status_code == 200, f"mode={mode}: {res.text}"

            body = res.json()

            assert body["failure_mode"] == mode
            assert body["final_status"] == expected_status

            if mode == "data_quality":
                assert len(body["recovery_steps"]) == 1
                assert body["recovery_steps"][0]["strategy"] == (
                    "QUARANTINE_INVALID_RECORDS"
                )
            elif mode == "stream_interrupt":
                assert all(
                    step["strategy"] == "CHECKPOINT_RECOVERY"
                    for step in body["recovery_steps"]
                )
            else:
                assert all(
                    step["strategy"] == "EXPONENTIAL_BACKOFF_RETRY"
                    for step in body["recovery_steps"]
                )


    def test_invalid_mode_returns_400(self, client):
        res = client.post("/api/recovery/simulate", json={"failure_mode": "bogus"})
        assert res.status_code == 400

    def test_failure_log_listing_and_filtering(self, client):
        client.post("/api/recovery/simulate", json={"failure_mode": "db_connection", "trigger_recovery": False})
        client.post("/api/recovery/simulate", json={"failure_mode": "data_quality", "trigger_recovery": True, "max_retries": 2})

        all_res = client.get("/api/recovery/failures?is_simulated=true")
        assert all_res.status_code == 200
        assert len(all_res.json()) >= 2

        resolved_res = client.get("/api/recovery/failures?resolved=true&is_simulated=true")
        assert resolved_res.status_code == 200
        for row in resolved_res.json():
            assert row["resolved"] is True

    def test_recovery_history_and_summary(self, client):
        client.post("/api/recovery/simulate", json={"failure_mode": "stream_interrupt", "trigger_recovery": True, "max_retries": 3})

        hist = client.get("/api/recovery/history?status=RECOVERED")
        assert hist.status_code == 200
        assert len(hist.json()) >= 1

        summary = client.get("/api/recovery/summary")
        assert summary.status_code == 200
        body = summary.json()
        assert body["total_failures"] >= 1
        assert "total_recovery_attempts" in body

    def test_checkpoint_state_endpoint(self, client):
        res = client.get("/api/recovery/checkpoint-state?run_id=test-inspect")
        assert res.status_code == 200
        assert "last_source_id" in res.json()
