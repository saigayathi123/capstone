"""Self-healing engine: exponential-backoff retries, checkpoint recovery, interrupted-job resumption."""

from __future__ import annotations

import logging
import math
import random
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import FailureLog, RecoveryHistory
from app.pipeline.checkpoint import (
    DEFAULT_PIPELINE_NAME,
    get_or_create_checkpoint,
    reset_checkpoint,
)
from app.pipeline.failure_detector import classify_exception, record_failure

logger = logging.getLogger("capstone.recovery")
settings = get_settings()


# ---------------------------------------------------------------------------
# Backoff calculator
# ---------------------------------------------------------------------------

def compute_backoff(
    attempt: int,
    *,
    base: float | None = None,
    cap: float | None = None,
    jitter: bool = True,
) -> float:
    """Full-jitter exponential backoff: min(cap, base * 2^(attempt-1)) * random [0,1]."""
    base_s = base if base is not None else settings.base_backoff_seconds
    cap_s  = cap  if cap  is not None else settings.max_backoff_seconds
    expo   = base_s * math.pow(2, max(0, attempt - 1))
    capped = min(expo, cap_s)
    return round(random.uniform(0, capped) if jitter else capped, 3)


# ---------------------------------------------------------------------------
# Recovery history writer
# ---------------------------------------------------------------------------

def _persist_recovery_attempt(
    db: Session,
    *,
    run_id: str,
    failure_log_id: Optional[int],
    attempt: int,
    max_attempts: int,
    backoff_seconds: float,
    strategy: str,
    status: str,
    details: Optional[str] = None,
    checkpoint_source_id: Optional[int] = None,
    checkpoint_watermark: Optional[datetime] = None,
) -> RecoveryHistory:
    history = RecoveryHistory(
        run_id=run_id,
        failure_log_id=failure_log_id,
        attempt_number=attempt,
        max_attempts=max_attempts,
        backoff_seconds=backoff_seconds,
        recovery_strategy=strategy,
        checkpoint_source_id=checkpoint_source_id,
        checkpoint_watermark=checkpoint_watermark,
        status=status,
        details=details,
        created_at=datetime.now(timezone.utc),
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


# ---------------------------------------------------------------------------
# Core retry wrapper
# ---------------------------------------------------------------------------

def run_with_retry(
    db: Session,
    task: Callable[..., Any],
    *,
    run_id: str,
    max_attempts: Optional[int] = None,
    base_backoff: Optional[float] = None,
    max_backoff: Optional[float] = None,
    task_kwargs: Optional[dict[str, Any]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Any:
    """Execute *task* with auto-retry and exponential backoff on transient failures.

    On each failure:
      1. Classify the exception via failure_detector.
      2. Persist a FailureLog row.
      3. Write a RecoveryHistory row with RETRYING status.
      4. Sleep for the computed backoff.
      5. Retry up to *max_attempts*.

    Non-recoverable or non-transient errors are re-raised immediately after logging.
    """
    resolved_max = max_attempts if max_attempts is not None else settings.max_retry_attempts
    kwargs = task_kwargs or {}
    failure_log_id: Optional[int] = None
    last_exc: Optional[BaseException] = None

    for attempt in range(1, resolved_max + 1):
        try:
            result = task(**kwargs)
            if failure_log_id is not None:
                # Mark the failure as resolved now that the retry succeeded
                fl = db.get(FailureLog, failure_log_id)
                if fl is not None:
                    fl.resolved = True
                    fl.resolved_at = datetime.now(timezone.utc)
                    db.commit()
                _persist_recovery_attempt(
                    db,
                    run_id=run_id,
                    failure_log_id=failure_log_id,
                    attempt=attempt,
                    max_attempts=resolved_max,
                    backoff_seconds=0.0,
                    strategy="EXPONENTIAL_BACKOFF_RETRY",
                    status="RECOVERED",
                    details=f"Succeeded on attempt {attempt} of {resolved_max}.",
                )
            return result

        except Exception as exc:
            last_exc = exc
            cls = classify_exception(exc)

            # Persist the failure on first occurrence
            if failure_log_id is None:
                fl = record_failure(db, exc, run_id=run_id)
                failure_log_id = fl.id

            backoff = compute_backoff(attempt, base=base_backoff, cap=max_backoff)
            is_last = attempt == resolved_max
            attempt_status = "EXHAUSTED" if is_last else "RETRYING"

            _persist_recovery_attempt(
                db,
                run_id=run_id,
                failure_log_id=failure_log_id,
                attempt=attempt,
                max_attempts=resolved_max,
                backoff_seconds=backoff,
                strategy=(
                    "EXPONENTIAL_BACKOFF_RETRY"
                    if cls.is_transient
                    else "SKIP_NON_RECOVERABLE"
                ),
                status=attempt_status,
                details=(
                    f"[{cls.failure_type.value}] {str(exc)[:512]} "
                    f"| transient={cls.is_transient} recoverable={cls.is_recoverable}"
                ),
            )

            if not cls.is_transient or not cls.is_recoverable:
                logger.error(
                    "Non-recoverable failure on attempt %d/%d [%s]: %s",
                    attempt, resolved_max, cls.failure_type.value, exc,
                )
                raise

            if is_last:
                logger.error(
                    "Max retry attempts (%d) exhausted for run %s: %s",
                    resolved_max, run_id, exc,
                )
                raise

            logger.warning(
                "Attempt %d/%d failed [%s], retrying after %.3fs: %s",
                attempt, resolved_max, cls.failure_type.value, backoff, exc,
            )
            sleep_fn(backoff)

    raise RuntimeError(f"run_with_retry: exhausted {resolved_max} attempts") from last_exc


# ---------------------------------------------------------------------------
# Checkpoint-based recovery helpers
# ---------------------------------------------------------------------------

def resume_from_checkpoint(
    db: Session,
    run_id: str,
    failure_log_id: Optional[int],
    *,
    pipeline_name: str = DEFAULT_PIPELINE_NAME,
) -> dict[str, Any]:
    """Read the current checkpoint watermark and return recovery metadata."""
    checkpoint = get_or_create_checkpoint(db, pipeline_name)
    _persist_recovery_attempt(
        db,
        run_id=run_id,
        failure_log_id=failure_log_id,
        attempt=1,
        max_attempts=1,
        backoff_seconds=0.0,
        strategy="CHECKPOINT_RECOVERY",
        checkpoint_source_id=checkpoint.last_source_id,
        checkpoint_watermark=checkpoint.last_watermark,
        status="RECOVERING",
        details=(
            f"Resuming from checkpoint watermark={checkpoint.last_watermark} "
            f"last_source_id={checkpoint.last_source_id}."
        ),
    )
    return {
        "last_watermark": checkpoint.last_watermark,
        "last_source_id": checkpoint.last_source_id,
        "last_customer_id": checkpoint.last_customer_id,
        "checkpoint_status": checkpoint.status,
        "total_records_committed": checkpoint.total_records_committed,
    }
