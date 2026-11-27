import React, { useState, useEffect, useCallback } from "react";
import { simulateFailure, fetchFailureLogs, fetchRecoveryHistory } from "../api/client";
import { StatusBadge, SeverityBadge, LoadingSpinner, Alert, EmptyState, fmtDate } from "../components/shared";

const SCENARIOS = [
  {
    id: "db_connection",
    icon: "bi-database-x",
    title: "Database Connection Error",
    desc: "Simulates a transient PostgreSQL connection failure. Triggers exponential-backoff retry (up to 4 attempts) and automatic recovery.",
    iconBg: "rgba(248,113,113,0.12)", iconColor: "var(--red-400)",
    severityLabel: "HIGH · Transient · Recoverable",
  },
  {
    id: "data_quality",
    icon: "bi-file-earmark-x",
    title: "Data Quality / Invalid Records",
    desc: "Injects malformed records with missing emails, negative spend, and invalid timestamps. Routes them to the dead-letter queue.",
    iconBg: "rgba(251,146,60,0.12)", iconColor: "var(--orange-400)",
    severityLabel: "MEDIUM · Non-transient · Dead-letter",
  },
  {
    id: "stream_interrupt",
    icon: "bi-lightning-charge-fill",
    title: "Stream Interruption",
    desc: "Simulates a mid-stream batch crash. Demonstrates checkpoint-based recovery to resume from the last committed watermark.",
    iconBg: "rgba(250,204,21,0.12)", iconColor: "var(--yellow-400)",
    severityLabel: "HIGH · Transient · Checkpoint Recovery",
  },
];

export default function FailureSimulation({ onRefreshKey }) {
  const [results, setResults]       = useState({});
  const [loading, setLoading]       = useState({});
  const [params, setParams]         = useState({ affected_records: 3, trigger_recovery: true, max_retries: 3 });
  const [recentFailures, setRecent] = useState([]);
  const [recentHistory, setHistory] = useState([]);
  const [listLoading, setListLoading] = useState(true);
  const [alert, setAlert]           = useState(null);

  const loadLists = useCallback(async () => {
    setListLoading(true);
    try {
      const [fl, rh] = await Promise.all([
        fetchFailureLogs({ is_simulated: true, limit: 15 }),
        fetchRecoveryHistory({ limit: 20 }),
      ]);
      setRecent(fl.data); setHistory(rh.data);
    } finally { setListLoading(false); }
  }, []);

  useEffect(() => { loadLists(); }, [loadLists, onRefreshKey]);

  const handleSimulate = async (mode) => {
    setLoading(p => ({ ...p, [mode]: true }));
    setResults(p => ({ ...p, [mode]: null }));
    setAlert(null);
    try {
      const r = await simulateFailure({ failure_mode: mode, ...params });
      setResults(p => ({ ...p, [mode]: r.data }));
      setAlert({ type: "success", msg: `Simulation complete: ${r.data.final_status} · Run ID: ${r.data.run_id}` });
      await loadLists();
    } catch (e) {
      setAlert({ type: "error", msg: e.response?.data?.detail || e.message });
    } finally { setLoading(p => ({ ...p, [mode]: false })); }
  };

  return (
    <div className="page-content">
      {alert && <Alert type={alert.type} onClose={() => setAlert(null)}>{alert.msg}</Alert>}

      {/* Params */}
      <div className="ec-card mb-4">
        <div className="ec-card-header"><span className="ec-card-title">Simulation Parameters</span></div>
        <div className="d-flex gap-4 flex-wrap align-items-end">
          <div>
            <label style={{ fontSize: 12, color: "var(--text-muted)", display: "block", marginBottom: 6 }}>Affected Records</label>
            <div className="d-flex gap-2">
              {[1, 3, 5, 10].map(n => (
                <button key={n} className={params.affected_records === n ? "btn-primary-custom" : "btn-outline-custom"}
                  style={{ padding: "6px 14px" }} onClick={() => setParams(p => ({ ...p, affected_records: n }))}>
                  {n}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label style={{ fontSize: 12, color: "var(--text-muted)", display: "block", marginBottom: 6 }}>Max Retries</label>
            <div className="d-flex gap-2">
              {[2, 3, 4].map(n => (
                <button key={n} className={params.max_retries === n ? "btn-primary-custom" : "btn-outline-custom"}
                  style={{ padding: "6px 14px" }} onClick={() => setParams(p => ({ ...p, max_retries: n }))}>
                  {n}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label style={{ fontSize: 12, color: "var(--text-muted)", display: "block", marginBottom: 6 }}>Auto-Recover</label>
            <div className="d-flex gap-2">
              {[{ v: true, l: "Yes" }, { v: false, l: "No" }].map(({ v, l }) => (
                <button key={l} className={params.trigger_recovery === v ? "btn-primary-custom" : "btn-outline-custom"}
                  style={{ padding: "6px 14px" }} onClick={() => setParams(p => ({ ...p, trigger_recovery: v }))}>
                  {l}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Scenario Cards */}
      <div className="row g-3 mb-4">
        {SCENARIOS.map(sc => (
          <div key={sc.id} className="col-lg-4">
            <div className="sim-card h-100 d-flex flex-column">
              <div className="sim-icon" style={{ background: sc.iconBg }}>
                <i className={`bi ${sc.icon}`} style={{ color: sc.iconColor }} />
              </div>
              <div style={{ fontWeight: 700, fontSize: 15, color: "var(--text-primary)", marginBottom: 8 }}>{sc.title}</div>
              <div style={{ fontSize: 13, color: "var(--text-muted)", lineHeight: 1.6, flex: 1 }}>{sc.desc}</div>
              <div style={{ fontSize: 11, color: sc.iconColor, marginTop: 10, fontWeight: 600 }}>{sc.severityLabel}</div>

              <button className="btn-danger-custom mt-3" style={{ width: "100%", justifyContent: "center", padding: 11 }}
                onClick={() => handleSimulate(sc.id)} disabled={loading[sc.id]}>
                {loading[sc.id] ? <><span className="ec-spinner" style={{ width: 14, height: 14 }} /> Simulating…</> : <><i className="bi bi-lightning-charge" /> Simulate</>}
              </button>

              {/* Result panel */}
              {results[sc.id] && (
                <div style={{ marginTop: 14, background: "var(--navy-900)", border: "1px solid var(--border-subtle)", borderRadius: 8, padding: 14 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10, alignItems: "center" }}>
                    <span style={{ fontSize: 11, color: "var(--text-muted)" }}>Result</span>
                    <StatusBadge status={results[sc.id].final_status === "RECOVERED" ? "RECOVERED" : "DETECTED"} />
                  </div>
                  <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>
                    <span style={{ color: "var(--cyan-400)" }}>{results[sc.id].run_id}</span>
                  </div>
                  <div style={{ fontSize: 11, marginBottom: 8 }}>
                    <span style={{ color: "var(--text-muted)" }}>Type: </span>
                    <span style={{ color: "var(--orange-400)" }}>{results[sc.id].failure_type}</span>
                    {"  ·  "}
                    <span style={{ color: "var(--text-muted)" }}>Severity: </span>
                    <span style={{ color: sc.iconColor }}>{results[sc.id].severity}</span>
                  </div>
                  {results[sc.id].recovery_steps?.length > 0 && (
                    <div>
                      <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6, fontWeight: 600 }}>Recovery Steps:</div>
                      {results[sc.id].recovery_steps.map((step, i) => (
                        <div key={i} style={{ fontSize: 11, padding: "4px 8px", marginBottom: 3, borderRadius: 5,
                          background: step.status === "RECOVERED" ? "rgba(74,222,128,0.08)" : "rgba(59,130,246,0.08)",
                          border: `1px solid ${step.status === "RECOVERED" ? "rgba(74,222,128,0.2)" : "rgba(59,130,246,0.15)"}` }}>
                          <span style={{ color: step.status === "RECOVERED" ? "var(--green-400)" : "var(--blue-400)" }}>
                            #{step.attempt} {step.status}
                          </span>
                          <span style={{ color: "var(--text-muted)", marginLeft: 8 }}>
                            backoff: {step.backoff_seconds}s · {step.strategy}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Recent Simulated Failures & Recovery History */}
      <div className="row g-3">
        <div className="col-lg-6">
          <div className="ec-card">
            <div className="ec-card-header">
              <span className="ec-card-title">Recent Simulated Failures</span>
              <button className="btn-outline-custom" onClick={loadLists} style={{ fontSize: 12, padding: "4px 10px" }}>
                <i className="bi bi-arrow-clockwise" />
              </button>
            </div>
            {listLoading ? <LoadingSpinner /> : recentFailures.length === 0 ? <EmptyState icon="bi-lightning" message="No simulations run yet." /> : (
              <div style={{ overflowX: "auto" }}>
                <table className="ec-table">
                  <thead><tr><th>Type</th><th>Severity</th><th>Resolved</th><th>Detected</th></tr></thead>
                  <tbody>
                    {recentFailures.map(f => (
                      <tr key={f.id}>
                        <td><span className="status-badge badge-high" style={{ fontSize: 10 }}>{f.failure_type}</span></td>
                        <td><SeverityBadge severity={f.severity} /></td>
                        <td><StatusBadge status={f.resolved ? "SUCCESS" : "FAILED"} /></td>
                        <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(f.detected_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <div className="col-lg-6">
          <div className="ec-card">
            <div className="ec-card-header"><span className="ec-card-title">Recovery Attempt Log</span></div>
            {listLoading ? <LoadingSpinner /> : recentHistory.length === 0 ? <EmptyState icon="bi-heart-pulse" message="No recovery attempts yet." /> : (
              <div style={{ overflowX: "auto" }}>
                <table className="ec-table">
                  <thead><tr><th>Attempt</th><th>Strategy</th><th>Status</th><th>Backoff</th><th>Time</th></tr></thead>
                  <tbody>
                    {recentHistory.map(h => (
                      <tr key={h.id}>
                        <td style={{ color: "var(--text-muted)" }}>{h.attempt_number}/{h.max_attempts}</td>
                        <td style={{ fontSize: 11, color: "var(--cyan-400)" }}>{h.recovery_strategy}</td>
                        <td><StatusBadge status={h.status} /></td>
                        <td style={{ color: "var(--yellow-400)" }}>{h.backoff_seconds}s</td>
                        <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(h.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
