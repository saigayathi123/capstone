"""API endpoints for failure simulation, recovery monitoring, and failure log queries."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FailureLog, RecoveryHistory
from app.pipeline.recovery_engine import resume_from_checkpoint
from app.schemas import (
    FailureLogRead,
    RecoveryHistoryRead,
    SimulateFailureRequest,
    SimulateFailureResponse,
)
from app.services.simulation_service import SIMULATION_REGISTRY, simulate_failure

router = APIRouter(prefix="/api/recovery", tags=["Failure Simulation & Recovery"])


# ---------------------------------------------------------------------------
# Failure simulation
# ---------------------------------------------------------------------------

@router.post("/simulate", response_model=SimulateFailureResponse)
def trigger_failure_simulation(
    payload: SimulateFailureRequest,
    db: Session = Depends(get_db),
):
    """Inject a controlled failure scenario (db_connection | data_quality | stream_interrupt)
    and optionally auto-trigger simulated recovery with exponential backoff retries."""
    if payload.failure_mode not in SIMULATION_REGISTRY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unknown failure_mode '{payload.failure_mode}'. "
                f"Valid options: {list(SIMULATION_REGISTRY.keys())}"
            ),
        )
    result = simulate_failure(
        db,
        failure_mode=payload.failure_mode,
        affected_records=payload.affected_records,
        trigger_recovery=payload.trigger_recovery,
        max_retries=payload.max_retries,
    )
    return result


# ---------------------------------------------------------------------------
# Failure log queries
# ---------------------------------------------------------------------------

@router.get("/failures", response_model=list[FailureLogRead])
def list_failure_logs(
    resolved: Optional[bool] = Query(default=None),
    is_simulated: Optional[bool] = Query(default=None),
    failure_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Return failure_logs with optional filtering on resolved, simulated, and type."""
    q = db.query(FailureLog)
    if resolved is not None:
        q = q.filter(FailureLog.resolved == resolved)
    if is_simulated is not None:
        q = q.filter(FailureLog.is_simulated == is_simulated)
    if failure_type:
        q = q.filter(FailureLog.failure_type == failure_type.upper())
    rows = q.order_by(FailureLog.detected_at.desc()).limit(limit).all()
    return [FailureLogRead.model_validate(r) for r in rows]


@router.get("/failures/{failure_id}", response_model=FailureLogRead)
def get_failure_log(failure_id: int, db: Session = Depends(get_db)):
    fl = db.get(FailureLog, failure_id)
    if fl is None:
        raise HTTPException(status_code=404, detail=f"FailureLog id={failure_id} not found.")
    return FailureLogRead.model_validate(fl)


# ---------------------------------------------------------------------------
# Recovery history queries
# ---------------------------------------------------------------------------

@router.get("/history", response_model=list[RecoveryHistoryRead])
def list_recovery_history(
    run_id: Optional[str] = Query(default=None),
    recovery_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Return recovery_history records with optional run_id and status filters."""
    q = db.query(RecoveryHistory)
    if run_id:
        q = q.filter(RecoveryHistory.run_id == run_id)
    if recovery_status:
        q = q.filter(RecoveryHistory.status == recovery_status.upper())
    rows = q.order_by(RecoveryHistory.created_at.desc()).limit(limit).all()
    return [RecoveryHistoryRead.model_validate(r) for r in rows]


@router.get("/summary")
def get_recovery_summary(db: Session = Depends(get_db)):
    """High-level recovery statistics for the dashboard."""
    total_failures   = db.query(FailureLog).count()
    resolved         = db.query(FailureLog).filter(FailureLog.resolved.is_(True)).count()
    unresolved       = total_failures - resolved
    simulated        = db.query(FailureLog).filter(FailureLog.is_simulated.is_(True)).count()
    total_recovery   = db.query(RecoveryHistory).count()
    recovered_count  = db.query(RecoveryHistory).filter(RecoveryHistory.status == "RECOVERED").count()
    retrying_count   = db.query(RecoveryHistory).filter(RecoveryHistory.status == "RETRYING").count()
    exhausted_count  = db.query(RecoveryHistory).filter(RecoveryHistory.status == "EXHAUSTED").count()
    return {
        "total_failures":        total_failures,
        "resolved_failures":     resolved,
        "unresolved_failures":   unresolved,
        "simulated_failures":    simulated,
        "total_recovery_attempts": total_recovery,
        "recovered":             recovered_count,
        "retrying":              retrying_count,
        "exhausted":             exhausted_count,
    }


# ---------------------------------------------------------------------------
# Checkpoint inspection for recovery
# ---------------------------------------------------------------------------

@router.get("/checkpoint-state")
def get_checkpoint_recovery_state(
    run_id: str = Query(default="recovery-inspect"),
    db: Session = Depends(get_db),
):
    """Read the last committed checkpoint for use as the recovery starting point."""
    return resume_from_checkpoint(db, run_id=run_id, failure_log_id=None)
