import React, { useState, useEffect, useCallback } from "react";
import { fetchHealth, fetchDbStatus, fetchPipelineRuns, fetchRecoverySummary, triggerPipeline, fetchCheckpoint } from "../api/client";
import { StatCard, StatusBadge, LoadingSpinner, Alert, fmtDate, fmtDuration, fmtNumber } from "../components/shared";

export default function Dashboard({ refreshKey }) {
  const [health, setHealth] = useState(null);
  const [dbStatus, setDbStatus] = useState(null);
  const [runs, setRuns] = useState([]);
  const [recovery, setRecovery] = useState(null);
  const [checkpoint, setCheckpoint] = useState(null);
  const [loading, setLoading] = useState(true);
  const [runLoading, setRunLoading] = useState(false);
  const [alert, setAlert] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [h, db, r, rec, cp] = await Promise.allSettled([
        fetchHealth(), fetchDbStatus(), fetchPipelineRuns({ limit: 8 }),
        fetchRecoverySummary(), fetchCheckpoint(),
      ]);
      if (h.status === "fulfilled") setHealth(h.value.data);
      if (db.status === "fulfilled") setDbStatus(db.value.data);
      if (r.status === "fulfilled") setRuns(r.value.data);
      if (rec.status === "fulfilled") setRecovery(rec.value.data);
      if (cp.status === "fulfilled") setCheckpoint(cp.value.data);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load, refreshKey]);

  const handleRunPipeline = async (mode) => {
    setRunLoading(true); setAlert(null);
    try {
      const res = await triggerPipeline({ mode, batch_size: 10 });
      const d = res.data;
      setAlert({ type: "success", msg: `Pipeline ${mode} run complete: ${d.records_loaded} loaded, ${d.records_failed} failed, ${d.duplicates_removed} duplicates removed.` });
      load();
    } catch (e) {
      setAlert({ type: "error", msg: e.response?.data?.detail || e.message });
    } finally { setRunLoading(false); }
  };

  const totalLoaded = dbStatus?.tables?.target_data ?? 0;
  const totalFails = recovery?.total_failures ?? 0;
  const successRate = runs.length
    ? Math.round((runs.filter(r => r.status === "SUCCESS").length / runs.length) * 100) : 0;
  const recoveredPct = recovery
    ? (recovery.total_failures > 0 ? Math.round((recovery.resolved_failures / recovery.total_failures) * 100) : 100) : 0;

  return (
    <div className="dashboard-page">
      {alert && <Alert type={alert.type} onClose={() => setAlert(null)}>{alert.msg}</Alert>}

      {/* KPI Row */}
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totalLoaded)} label="Records in Target DB" icon="bi-table"
            accentColor="var(--blue-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={`${successRate}%`} label="Pipeline Success Rate" icon="bi-check-circle"
            accentColor="var(--green-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totalFails)} label="Total Failures Detected" icon="bi-shield-exclamation"
            accentColor="var(--red-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={`${recoveredPct}%`} label="Recovery Rate" icon="bi-heart-pulse"
            accentColor="var(--purple-400)" loading={loading} />
        </div>
      </div>

      <div className="row g-3 mb-4">
        {/* System Status */}
        <div className="col-lg-4">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title">System Status</span>
              <StatusBadge status={health?.database?.connected ? "IDLE" : "FAILED"} />
            </div>
            <div style={{ fontSize: 13 }}>
              {[
                { label: "API Server", val: health?.api === "online" ? "Online" : "Offline", ok: health?.api === "online" },
                { label: "PostgreSQL", val: health?.database?.connected ? "Connected" : "Disconnected", ok: health?.database?.connected },
                { label: "Checkpoint", val: checkpoint?.status || "—", ok: checkpoint?.status === "IDLE" },
                { label: "Records Committed", val: fmtNumber(checkpoint?.total_records_committed), ok: true },
                { label: "Last Watermark", val: checkpoint?.last_watermark ? fmtDate(checkpoint.last_watermark) : "No runs yet", ok: true },
              ].map(({ label, val, ok }) => (
                <div key={label} className="d-flex justify-content-between align-items-center py-2"
                  style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                  <span style={{ color: "var(--text-muted)", fontSize: 12 }}>{label}</span>
                  <span style={{ color: ok ? "var(--text-primary)" : "var(--red-400)", fontWeight: 500, fontSize: 13 }}>{val}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Quick Actions */}
        <div className="col-lg-4">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title">Quick Actions</span>
            </div>
            <div className="d-flex flex-column gap-2">
              {[
                { label: "Run Incremental ETL", icon: "bi-arrow-repeat", fn: () => handleRunPipeline("INCREMENTAL"), color: "btn-primary-custom" },
                { label: "Run Full ETL Load", icon: "bi-database-fill-up", fn: () => handleRunPipeline("FULL"), color: "btn-outline-custom" },
              ].map(({ label, icon, fn, color }) => (
                <button key={label} className={color} onClick={fn} disabled={runLoading}
                  style={{ width: "100%", justifyContent: "center", padding: "11px" }}>
                  {runLoading ? <span className="ec-spinner" /> : <i className={`bi ${icon}`} />}
                  {label}
                </button>
              ))}
              <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: 10, marginTop: 4 }}>
                <div className="row g-2">
                  {[
                    { label: "Source Rows", val: fmtNumber(dbStatus?.tables?.source_data) },
                    { label: "Dead Letter", val: fmtNumber(dbStatus?.tables?.dead_letter_records) },
                    { label: "Exec Logs", val: fmtNumber(dbStatus?.tables?.pipeline_execution_logs) },
                    { label: "Recovery", val: fmtNumber(dbStatus?.tables?.recovery_history) },
                  ].map(({ label, val }) => (
                    <div key={label} className="col-6">
                      <div style={{ background: "var(--navy-800)", borderRadius: 8, padding: "8px 12px" }}>
                        <div style={{ fontSize: 18, fontWeight: 700, color: "var(--text-primary)" }}>{loading ? "—" : val}</div>
                        <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>{label}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Recovery Summary */}
        <div className="col-lg-4">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title">Recovery Engine</span>
            </div>
            {loading ? <LoadingSpinner /> : recovery ? (
              <div>
                {[
                  { label: "Total Failures", val: recovery.total_failures, color: "var(--red-400)" },
                  { label: "Resolved", val: recovery.resolved_failures, color: "var(--green-400)" },
                  { label: "Unresolved", val: recovery.unresolved_failures, color: "var(--orange-400)" },
                  { label: "Simulated", val: recovery.simulated_failures, color: "var(--cyan-400)" },
                  { label: "Recovery Attempts", val: recovery.total_recovery_attempts, color: "var(--blue-400)" },
                  { label: "Recovered", val: recovery.recovered, color: "var(--green-400)" },
                  { label: "Exhausted", val: recovery.exhausted, color: "var(--red-400)" },
                ].map(({ label, val, color }) => (
                  <div key={label} className="d-flex justify-content-between align-items-center py-2"
                    style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                    <span style={{ color: "var(--text-muted)", fontSize: 12 }}>{label}</span>
                    <span style={{ color, fontWeight: 600, fontSize: 14 }}>{val ?? 0}</span>
                  </div>
                ))}
              </div>
            ) : <span style={{ color: "var(--text-muted)", fontSize: 13 }}>No data</span>}
          </div>
        </div>
      </div>

      {/* Recent Runs */}
      <div className="ec-card">
        <div className="ec-card-header">
          <span className="ec-card-title">Recent Pipeline Runs</span>
          <button className="btn-outline-custom" onClick={load} style={{ fontSize: 12, padding: "4px 10px" }}>
            <i className="bi bi-arrow-clockwise" /> Refresh
          </button>
        </div>
        {loading ? <LoadingSpinner /> : runs.length === 0 ? (
          <div className="empty-state"><i className="bi bi-inbox" /><p>No pipeline runs yet. Load a dataset and trigger a run.</p></div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="ec-table">
              <thead><tr>
                <th>Run ID</th><th>Mode</th><th>Status</th>
                <th>Extracted</th><th>Loaded</th><th>Failed</th><th>Dupes</th>
                <th>Duration</th><th>Started</th>
              </tr></thead>
              <tbody>
                {runs.map(run => (
                  <tr key={run.run_id}>
                    <td><code style={{ fontSize: 11, color: "var(--cyan-400)" }}>{run.run_id}</code></td>
                    <td><span className="status-badge badge-idle">{run.execution_mode}</span></td>
                    <td><StatusBadge status={run.status} /></td>
                    <td style={{ color: "var(--blue-400)", fontWeight: 600 }}>{fmtNumber(run.records_extracted)}</td>
                    <td style={{ color: "var(--green-400)", fontWeight: 600 }}>{fmtNumber(run.records_loaded)}</td>
                    <td style={{ color: run.records_failed > 0 ? "var(--red-400)" : "var(--text-muted)" }}>{fmtNumber(run.records_failed)}</td>
                    <td style={{ color: "var(--yellow-400)" }}>{fmtNumber(run.duplicates_removed)}</td>
                    <td style={{ color: "var(--text-muted)" }}>{fmtDuration(run.duration_ms)}</td>
                    <td style={{ color: "var(--text-muted)", fontSize: 12 }}>{fmtDate(run.started_at)}</td>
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
