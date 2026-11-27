
"""Controlled failure simulation service.

Injects database, data-quality, and stream-interruption failures,
records their classification, and simulates the appropriate recovery.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import (
    DeadLetterRecord,
    FailureLog,
    SourceData,
)
from app.pipeline.failure_detector import (
    SimulatedDatabaseConnectionError,
    SimulatedDataQualityError,
    SimulatedStreamInterruptionError,
    record_failure,
)
from app.pipeline.recovery_engine import (
    _persist_recovery_attempt,
    compute_backoff,
)


# ---------------------------------------------------------------------------
# Failure simulation registry
# ---------------------------------------------------------------------------

SIMULATION_REGISTRY: dict[str, type[Exception]] = {
    "db_connection": SimulatedDatabaseConnectionError,
    "data_quality": SimulatedDataQualityError,
    "stream_interrupt": SimulatedStreamInterruptionError,
}


# ---------------------------------------------------------------------------
# Main simulation service
# ---------------------------------------------------------------------------

def simulate_failure(
    db: Session,
    failure_mode: str,
    *,
    affected_records: int = 3,
    trigger_recovery: bool = True,
    max_retries: int = 3,
) -> dict[str, Any]:
    """Simulate a failure and execute its appropriate recovery strategy.

    Recovery behavior:
      - db_connection: exponential-backoff retry simulation.
      - stream_interrupt: checkpoint-recovery simulation.
      - data_quality: quarantine invalid records without retrying them.

    No actual database outage or stream interruption is performed.
    """

    # Validate the requested failure mode.
    exc_cls = SIMULATION_REGISTRY.get(failure_mode)

    if exc_cls is None:
        raise ValueError(
            f"Unknown failure_mode '{failure_mode}'. "
            f"Valid modes: {list(SIMULATION_REGISTRY.keys())}"
        )

    if affected_records < 0:
        raise ValueError("affected_records cannot be negative.")

    if trigger_recovery and max_retries < 1:
        raise ValueError("max_retries must be at least 1.")

    run_id = f"sim-{uuid.uuid4().hex[:10]}"
    now_utc = datetime.now(timezone.utc)

    # -----------------------------------------------------------------------
    # 1. Raise, classify, and record the simulated failure
    # -----------------------------------------------------------------------

    try:
        raise exc_cls(
            f"[SIMULATED] {failure_mode.upper()} error triggered by user "
            f"at {now_utc.isoformat()} "
            f"(affected_records={affected_records})"
        )

    except Exception as exc:
        failure_log: FailureLog = record_failure(
            db,
            exc,
            run_id=run_id,
            is_simulated=True,
        )

    recovery_steps: list[dict[str, Any]] = []
    final_status = "DETECTED"

    # -----------------------------------------------------------------------
    # 2. Execute the appropriate recovery strategy
    # -----------------------------------------------------------------------

    if trigger_recovery:

        # -------------------------------------------------------------------
        # DATA QUALITY: quarantine invalid records instead of retrying
        # -------------------------------------------------------------------

        if failure_mode == "data_quality":

            history_row = _persist_recovery_attempt(
                db,
                run_id=run_id,
                failure_log_id=failure_log.id,
                attempt=1,
                max_attempts=1,
                backoff_seconds=0,
                strategy="QUARANTINE_INVALID_RECORDS",
                status="QUARANTINED",
                details=(
                    f"Quarantined {affected_records} invalid records. "
                    "Data-quality failures are non-transient and are not "
                    "eligible for automatic retry."
                ),
            )

            recovery_steps.append(
                {
                    "attempt": 1,
                    "status": "QUARANTINED",
                    "backoff_seconds": 0,
                    "strategy": "QUARANTINE_INVALID_RECORDS",
                    "history_id": history_row.id,
                }
            )

            final_status = "QUARANTINED"

        # -------------------------------------------------------------------
        # DATABASE / STREAM: simulate retry or checkpoint recovery
        # -------------------------------------------------------------------

        else:

            for attempt in range(1, max_retries + 1):

                backoff = compute_backoff(
                    attempt,
                    jitter=False,
                )

                is_last = attempt == max_retries

                attempt_status = (
                    "RECOVERED" if is_last else "RETRYING"
                )

                if failure_mode == "stream_interrupt":
                    strategy = "CHECKPOINT_RECOVERY"
                else:
                    strategy = "EXPONENTIAL_BACKOFF_RETRY"

                details = (
                    f"Simulated recovery attempt {attempt}/{max_retries} "
                    f"for mode='{failure_mode}'. "
                )

                if is_last:
                    details += "Simulated recovery successful."
                else:
                    details += (
                        f"Waiting {backoff:.2f}s before the next retry."
                    )

                history_row = _persist_recovery_attempt(
                    db,
                    run_id=run_id,
                    failure_log_id=failure_log.id,
                    attempt=attempt,
                    max_attempts=max_retries,
                    backoff_seconds=backoff,
                    strategy=strategy,
                    status=attempt_status,
                    details=details,
                )

                recovery_steps.append(
                    {
                        "attempt": attempt,
                        "status": attempt_status,
                        "backoff_seconds": backoff,
                        "strategy": strategy,
                        "history_id": history_row.id,
                    }
                )

            final_status = "RECOVERED"

        # -------------------------------------------------------------------
        # 3. Mark the simulated failure as resolved
        # -------------------------------------------------------------------

        failure_log.resolved = True
        failure_log.resolved_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(failure_log)

    # -----------------------------------------------------------------------
    # 4. Create simulated invalid records and dead-letter entries
    # -----------------------------------------------------------------------

    if failure_mode == "data_quality" and affected_records > 0:

        for i in range(affected_records):

            customer_id = (
                f"SIM-DLQ-{run_id[:6].upper()}-{i + 1:03d}"
            )

            raw_payload = {
                "customer_id": customer_id,
                "note": "simulated invalid record",
            }

            # Store the invalid source record as quarantined.
            db.add(
                SourceData(
                    source_file="__simulation__",
                    dataset_name="simulation",
                    row_number=i + 1,
                    customer_id=customer_id,
                    processed_status="QUARANTINED",
                    raw_payload=raw_payload,
                )
            )

            # Store its corresponding dead-letter record.
            db.add(
                DeadLetterRecord(
                    run_id=run_id,
                    source_file="__simulation__",
                    customer_id=customer_id,
                    raw_payload=raw_payload,
                    validation_errors=(
                        "SIMULATED: missing email; "
                        "negative total_spend; "
                        "invalid timestamp"
                    ),
                    reprocessed=False,
                )
            )

        db.commit()

    # -----------------------------------------------------------------------
    # 5. Return simulation report
    # -----------------------------------------------------------------------

    return {
        "run_id": run_id,
        "failure_mode": failure_mode,
        "failure_log_id": failure_log.id,
        "failure_type": failure_log.failure_type,
        "severity": failure_log.severity,
        "is_simulated": True,
        "trigger_recovery": trigger_recovery,
        "affected_records": affected_records,
        "recovery_steps": recovery_steps,
        "final_status": final_status,
        "simulated_at": now_utc.isoformat(),
    }
