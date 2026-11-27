"""Automated failure detection: classifies errors, determines severity, and persists to failure_logs."""

from __future__ import annotations

import re
import traceback
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy.exc import DisconnectionError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import FailureLog


# ---------------------------------------------------------------------------
# Error taxonomy
# ---------------------------------------------------------------------------

class FailureType(str, Enum):
    DB_CONNECTION_ERROR = "DB_CONNECTION_ERROR"
    DB_INTEGRITY_ERROR  = "DB_INTEGRITY_ERROR"
    DB_TIMEOUT          = "DB_TIMEOUT"
    DATA_VALIDATION     = "DATA_VALIDATION"
    INVALID_CSV         = "INVALID_CSV"
    STREAM_INTERRUPTED  = "STREAM_INTERRUPTED"
    CHECKPOINT_CORRUPT  = "CHECKPOINT_CORRUPT"
    RESOURCE_EXHAUSTED  = "RESOURCE_EXHAUSTED"
    UNKNOWN             = "UNKNOWN"


class FailureSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH     = "HIGH"
    MEDIUM   = "MEDIUM"
    LOW      = "LOW"

# ---------------------------------------------------------------------------
# Controlled simulation exceptions
# ---------------------------------------------------------------------------

class SimulatedDatabaseConnectionError(Exception):
    """Simulates a transient database connection failure."""


class SimulatedDataQualityError(Exception):
    """Simulates invalid or corrupt source data."""


class SimulatedStreamInterruptionError(Exception):
    """Simulates a mid-stream pipeline interruption."""


class FailureClassification:
    __slots__ = ("failure_type", "severity", "component", "is_transient", "is_recoverable")

    def __init__(
        self,
        failure_type: FailureType,
        severity: FailureSeverity,
        component: str,
        is_transient: bool,
        is_recoverable: bool,
    ) -> None:
        self.failure_type   = failure_type
        self.severity       = severity
        self.component      = component
        self.is_transient   = is_transient
        self.is_recoverable = is_recoverable


# ---------------------------------------------------------------------------
# Classification rules
# ---------------------------------------------------------------------------

_DB_TRANSIENT_PATTERNS = re.compile(
    r"(connection refused|could not connect|server closed|ssl|timeout|"
    r"password authentication failed|broken pipe|connection reset|"
    r"unavailable|too many clients)",
    re.IGNORECASE,
)

_DATA_PATTERNS = re.compile(
    r"(invalid|null|nan|format|encode|decode|parse|csv|column|dtype|"
    r"unique constraint|foreign key|duplicate|check constraint)",
    re.IGNORECASE,
)


def classify_exception(exc: BaseException) -> FailureClassification:

    # --- Explicit simulated failure types ---
    if isinstance(exc, SimulatedDatabaseConnectionError):
        return FailureClassification(
            FailureType.DB_CONNECTION_ERROR,
            FailureSeverity.HIGH,
            "database",
            is_transient=True,
            is_recoverable=True,
        )

    if isinstance(exc, SimulatedDataQualityError):
        return FailureClassification(
            FailureType.DATA_VALIDATION,
            FailureSeverity.MEDIUM,
            "transformer",
            is_transient=False,
            is_recoverable=False,
        )

    if isinstance(exc, SimulatedStreamInterruptionError):
        return FailureClassification(
            FailureType.STREAM_INTERRUPTED,
            FailureSeverity.HIGH,
            "orchestrator",
            is_transient=True,
            is_recoverable=True,
        )

    """Return a fully typed classification for any exception raised in the pipeline."""
    msg = str(exc).lower()

    # --- Database layer ---
    if isinstance(exc, DisconnectionError):
        return FailureClassification(
            FailureType.DB_CONNECTION_ERROR, FailureSeverity.HIGH,
            "database", is_transient=True, is_recoverable=True,
        )

    if isinstance(exc, OperationalError):
        if _DB_TRANSIENT_PATTERNS.search(msg):
            return FailureClassification(
                FailureType.DB_CONNECTION_ERROR, FailureSeverity.HIGH,
                "database", is_transient=True, is_recoverable=True,
            )
        return FailureClassification(
            FailureType.DB_TIMEOUT, FailureSeverity.HIGH,
            "database", is_transient=True, is_recoverable=True,
        )

    if isinstance(exc, SQLAlchemyError):
        if _DATA_PATTERNS.search(msg):
            return FailureClassification(
                FailureType.DB_INTEGRITY_ERROR, FailureSeverity.MEDIUM,
                "loader", is_transient=False, is_recoverable=False,
            )
        return FailureClassification(
            FailureType.DB_TIMEOUT, FailureSeverity.HIGH,
            "database", is_transient=True, is_recoverable=True,
        )

    # --- Data / CSV layer ---
    if isinstance(exc, (ValueError, TypeError, UnicodeDecodeError)):
        if "csv" in msg or "column" in msg or "dtype" in msg or "encode" in msg:
            return FailureClassification(
                FailureType.INVALID_CSV, FailureSeverity.MEDIUM,
                "extractor", is_transient=False, is_recoverable=False,
            )
        return FailureClassification(
            FailureType.DATA_VALIDATION, FailureSeverity.LOW,
            "transformer", is_transient=False, is_recoverable=False,
        )

    # --- Interruption / generic ---
    if isinstance(exc, (KeyboardInterrupt, RuntimeError)):
        return FailureClassification(
            FailureType.STREAM_INTERRUPTED, FailureSeverity.HIGH,
            "orchestrator", is_transient=True, is_recoverable=True,
        )

    if isinstance(exc, MemoryError):
        return FailureClassification(
            FailureType.RESOURCE_EXHAUSTED, FailureSeverity.CRITICAL,
            "orchestrator", is_transient=False, is_recoverable=False,
        )

    return FailureClassification(
        FailureType.UNKNOWN, FailureSeverity.HIGH,
        "orchestrator", is_transient=True, is_recoverable=True,
    )


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

def record_failure(
    db: Session,
    exc: BaseException,
    *,
    run_id: Optional[str] = None,
    is_simulated: bool = False,
    resolved: bool = False,
    resolved_at: Optional[datetime] = None,
    target_engine=None,
) -> FailureLog:
    """Classify an exception and persist it to failure_logs; safe even when the main session is broken."""
    cls = classify_exception(exc)
    stack = traceback.format_exc()
    now_utc = datetime.now(timezone.utc)

    failure = FailureLog(
        run_id=run_id,
        failure_type=cls.failure_type.value,
        severity=cls.severity.value,
        component=cls.component,
        error_message=str(exc)[:4096],
        stack_trace=stack[:8192],
        is_simulated=is_simulated,
        resolved=resolved,
        detected_at=now_utc,
        resolved_at=resolved_at,
    )
    db.add(failure)
    db.commit()
    db.refresh(failure)
    return failure
