import React, { useState, useEffect, useCallback } from "react";
import { fetchRecoverySummary, fetchRecoveryHistory, fetchCheckpointState, fetchFailureLogs } from "../api/client";
import { StatCard, StatusBadge, LoadingSpinner, EmptyState, fmtDate, fmtNumber } from "../components/shared";

export default function AutomatedRecovery({ onRefreshKey }) {
  const [summary, setSummary]     = useState(null);
  const [history, setHistory]     = useState([]);
  const [cpState, setCpState]     = useState(null);
  const [unresFails, setUnresFails] = useState([]);
  const [loading, setLoading]     = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [s, h, cp, uf] = await Promise.allSettled([
        fetchRecoverySummary(),
        fetchRecoveryHistory({ limit: 25 }),
        fetchCheckpointState("dashboard"),
        fetchFailureLogs({ resolved: false, limit: 15 }),
      ]);
      if (s.status  === "fulfilled") setSummary(s.value.data);
      if (h.status  === "fulfilled") setHistory(h.value.data);
      if (cp.status === "fulfilled") setCpState(cp.value.data);
      if (uf.status === "fulfilled") setUnresFails(uf.value.data);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load, onRefreshKey]);

  const STRATEGY_COLORS = {
    EXPONENTIAL_BACKOFF_RETRY: "var(--blue-400)",
    CHECKPOINT_RECOVERY: "var(--cyan-400)",
    SKIP_NON_RECOVERABLE: "var(--orange-400)",
  };

  return (
    <div className="page-content">
      <div className="row g-3 mb-4">
        {[
          { val: summary?.total_recovery_attempts, label: "Total Recovery Attempts", icon: "bi-arrow-repeat", color: "var(--blue-400)" },
          { val: summary?.recovered, label: "Recovered Successfully", icon: "bi-shield-check", color: "var(--green-400)" },
          { val: summary?.retrying, label: "Currently Retrying", icon: "bi-hourglass-split", color: "var(--yellow-400)" },
          { val: summary?.exhausted, label: "Attempts Exhausted", icon: "bi-x-octagon", color: "var(--red-400)" },
        ].map(({ val, label, icon, color }) => (
          <div key={label} className="col-sm-6 col-xl-3">
            <StatCard value={fmtNumber(val ?? 0)} label={label} icon={icon} accentColor={color} loading={loading} />
          </div>
        ))}
      </div>

      <div className="row g-3 mb-4">
        {/* Checkpoint state */}
        <div className="col-lg-5">
          <div className="ec-card h-100">
            <div className="ec-card-header"><span className="ec-card-title">Checkpoint Recovery State</span></div>
            {loading ? <LoadingSpinner /> : cpState ? (
              [
                { label: "Last Watermark",         val: cpState.last_watermark ? fmtDate(cpState.last_watermark) : "No runs yet" },
                { label: "Last Source ID",         val: fmtNumber(cpState.last_source_id) },
                { label: "Last Customer ID",       val: cpState.last_customer_id || "—" },
                { label: "Checkpoint Status",      val: cpState.checkpoint_status },
                { label: "Records Committed",      val: fmtNumber(cpState.total_records_committed) },
              ].map(({ label, val }) => (
                <div key={label} className="d-flex justify-content-between py-2"
                  style={{ borderBottom: "1px solid var(--border-subtle)", fontSize: 13 }}>
                  <span style={{ color: "var(--text-muted)" }}>{label}</span>
                  <span style={{ color: "var(--text-primary)", fontWeight: 500 }}>{val}</span>
                </div>
              ))
            ) : <EmptyState icon="bi-clock-history" message="Checkpoint not available." />}
          </div>
        </div>

        {/* Unresolved failures */}
        <div className="col-lg-7">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title" style={{ color: "var(--red-400)" }}>
                <i className="bi bi-exclamation-triangle-fill me-2" />Unresolved Failures ({unresFails.length})
              </span>
            </div>
            {loading ? <LoadingSpinner /> : unresFails.length === 0 ? (
              <div className="empty-state">
                <i className="bi bi-shield-check" style={{ color: "var(--green-400)" }} />
                <p style={{ color: "var(--green-400)" }}>No unresolved failures — system healthy.</p>
              </div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="ec-table">
                  <thead><tr><th>Type</th><th>Component</th><th>Severity</th><th>Simulated</th><th>Detected</th><th>Error</th></tr></thead>
                  <tbody>
                    {unresFails.map(f => (
                      <tr key={f.id}>
                        <td><span className="status-badge badge-high" style={{ fontSize: 10 }}>{f.failure_type}</span></td>
                        <td style={{ color: "var(--cyan-400)", fontSize: 12 }}>{f.component}</td>
                        <td><span className={`status-badge ${f.severity === "CRITICAL" ? "badge-critical" : f.severity === "HIGH" ? "badge-high" : "badge-medium"}`}>{f.severity}</span></td>
                        <td><StatusBadge status={f.is_simulated ? "WARNING" : "IDLE"} /></td>
                        <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(f.detected_at)}</td>
                        <td style={{ maxWidth: 220, fontSize: 11, color: "var(--orange-400)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {f.error_message}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recovery history */}
      <div className="ec-card">
        <div className="ec-card-header">
          <span className="ec-card-title">Recovery History ({history.length})</span>
          <button className="btn-outline-custom" onClick={load} style={{ fontSize: 12, padding: "4px 10px" }}>
            <i className="bi bi-arrow-clockwise" />
          </button>
        </div>
        {loading ? <LoadingSpinner /> : history.length === 0 ? <EmptyState icon="bi-heart-pulse" message="No recovery attempts recorded yet." /> : (
          <div style={{ overflowX: "auto" }}>
            <table className="ec-table">
              <thead><tr>
                <th>ID</th><th>Run ID</th><th>Attempt</th><th>Strategy</th>
                <th>Status</th><th>Backoff (s)</th><th>CP Watermark</th><th>Details</th><th>Created</th>
              </tr></thead>
              <tbody>
                {history.map(h => (
                  <tr key={h.id}>
                    <td style={{ color: "var(--text-muted)", fontSize: 11 }}>{h.id}</td>
                    <td><code style={{ fontSize: 10, color: "var(--text-muted)" }}>{h.run_id}</code></td>
                    <td style={{ color: "var(--text-secondary)" }}>{h.attempt_number}/{h.max_attempts}</td>
                    <td>
                      <span style={{ fontSize: 11, color: STRATEGY_COLORS[h.recovery_strategy] || "var(--text-muted)" }}>
                        {h.recovery_strategy}
                      </span>
                    </td>
                    <td><StatusBadge status={h.status} /></td>
                    <td style={{ color: "var(--yellow-400)", fontFamily: "monospace" }}>{h.backoff_seconds}</td>
                    <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{h.checkpoint_watermark ? fmtDate(h.checkpoint_watermark) : "—"}</td>
                    <td style={{ maxWidth: 260, fontSize: 11, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={h.details}>
                      {h.details || "—"}
                    </td>
                    <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(h.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
