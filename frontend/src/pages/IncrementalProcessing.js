import React, { useState, useEffect, useCallback } from "react";
import { triggerPipeline, fetchPipelineRuns, fetchCheckpoint, resetCheckpoint } from "../api/client";
import { StatCard, StatusBadge, LoadingSpinner, Alert, EmptyState, fmtDate, fmtDuration, fmtNumber } from "../components/shared";

export default function IncrementalProcessing({ onRefreshKey }) {
  const [runs, setRuns]             = useState([]);
  const [checkpoint, setCheckpoint] = useState(null);
  const [loading, setLoading]       = useState(true);
  const [runLoading, setRunLoading] = useState(false);
  const [resetLoading, setResetLoading] = useState(false);
  const [mode, setMode]             = useState("INCREMENTAL");
  const [batchSize, setBatchSize]   = useState(10);
  const [alert, setAlert]           = useState(null);
  const [expanded, setExpanded]     = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [r, cp] = await Promise.all([fetchPipelineRuns({ limit: 20 }), fetchCheckpoint()]);
      setRuns(r.data); setCheckpoint(cp.data);
    } catch (e) { setAlert({ type: "error", msg: e.message }); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load, onRefreshKey]);

  const handleRun = async () => {
    setRunLoading(true); setAlert(null);
    try {
      const r = await triggerPipeline({ mode, batch_size: Number(batchSize) });
      const d = r.data;
      setAlert({
        type: d.status === "FAILED" ? "error" : d.status === "PARTIAL_SUCCESS" ? "warning" : "success",
        msg: `Run ${d.run_id}: ${d.records_loaded} loaded · ${d.records_failed} failed · ${d.duplicates_removed} dupes · ${fmtDuration(d.duration_ms)}`
      });
      await load();
    } catch (e) { setAlert({ type: "error", msg: e.response?.data?.detail || e.message }); }
    finally { setRunLoading(false); }
  };

  const handleReset = async (resetSource) => {
    if (!window.confirm("Reset watermark checkpoint?" + (resetSource ? " Source rows will be re-queued as PENDING." : ""))) return;
    setResetLoading(true);
    try {
      const r = await resetCheckpoint({ reset_source_status: resetSource });
      setAlert({ type: "success", msg: `Checkpoint reset. total_records_committed → ${r.data.total_records_committed}` });
      setCheckpoint(r.data);
    } catch (e) { setAlert({ type: "error", msg: e.response?.data?.detail || e.message }); }
    finally { setResetLoading(false); }
  };

  const totals = {
    extracted: runs.reduce((s, r) => s + (r.records_extracted || 0), 0),
    loaded:    runs.reduce((s, r) => s + (r.records_loaded || 0), 0),
    failed:    runs.reduce((s, r) => s + (r.records_failed || 0), 0),
    dupes:     runs.reduce((s, r) => s + (r.duplicates_removed || 0), 0),
  };

  return (
    <div className="page-content">
      {alert && <Alert type={alert.type} onClose={() => setAlert(null)}>{alert.msg}</Alert>}

      {/* Stats */}
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totals.extracted)} label="Total Extracted" icon="bi-arrow-down-circle" accentColor="var(--blue-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totals.loaded)} label="Total Loaded (UPSERT)" icon="bi-database-fill-up" accentColor="var(--green-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totals.failed)} label="Total Quarantined" icon="bi-slash-circle" accentColor="var(--red-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(totals.dupes)} label="Duplicates Removed" icon="bi-copy" accentColor="var(--yellow-400)" loading={loading} />
        </div>
      </div>

      <div className="row g-3 mb-4">
        {/* Run controls */}
        <div className="col-lg-5">
          <div className="ec-card h-100">
            <div className="ec-card-header"><span className="ec-card-title">Trigger ETL Run</span></div>
            <div className="mb-3">
              <label style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6, display: "block" }}>Execution Mode</label>
              <div className="d-flex gap-2">
                {["INCREMENTAL", "FULL"].map(m => (
                  <button key={m} className={mode === m ? "btn-primary-custom" : "btn-outline-custom"}
                    style={{ flex: 1, justifyContent: "center" }} onClick={() => setMode(m)}>
                    <i className={`bi ${m === "INCREMENTAL" ? "bi-arrow-repeat" : "bi-database-fill-up"}`} />
                    {m}
                  </button>
                ))}
              </div>
            </div>
            <div className="mb-3">
              <label style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6, display: "block" }}>Batch Size</label>
              <div className="d-flex gap-2">
                {[5, 10, 20, 50].map(b => (
                  <button key={b} className={batchSize === b ? "btn-primary-custom" : "btn-outline-custom"}
                    style={{ flex: 1, justifyContent: "center", padding: "7px 4px" }}
                    onClick={() => setBatchSize(b)}>{b}</button>
                ))}
              </div>
            </div>
            <div className="mb-3" style={{ background: "var(--navy-800)", borderRadius: 8, padding: "12px 14px", fontSize: 12.5, color: "var(--text-muted)" }}>
              <i className="bi bi-info-circle me-2" style={{ color: "var(--blue-400)" }} />
              {mode === "INCREMENTAL"
                ? "Extracts records with updated_at > last committed watermark. Only new and modified rows."
                : "Reprocesses all PENDING/FAILED source rows. Useful after a checkpoint reset."}
            </div>
            <button className="btn-primary-custom" style={{ width: "100%", justifyContent: "center", padding: 12 }}
              onClick={handleRun} disabled={runLoading}>
              {runLoading ? <><span className="ec-spinner" /> Running…</> : <><i className="bi bi-play-fill" /> Run Pipeline ({mode})</>}
            </button>

            <div style={{ borderTop: "1px solid var(--border-subtle)", marginTop: 16, paddingTop: 14 }}>
              <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 10 }}>⚠ Checkpoint Reset Actions</div>
              <div className="d-flex gap-2">
                <button className="btn-outline-custom" style={{ flex: 1, fontSize: 12, justifyContent: "center" }}
                  onClick={() => handleReset(false)} disabled={resetLoading}>
                  <i className="bi bi-arrow-counterclockwise" /> Reset Watermark
                </button>
                <button className="btn-danger-custom" style={{ flex: 1, fontSize: 12, justifyContent: "center" }}
                  onClick={() => handleReset(true)} disabled={resetLoading}>
                  <i className="bi bi-fire" /> Reset + Re-queue
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Checkpoint */}
        <div className="col-lg-7">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title">Checkpoint State</span>
              <StatusBadge status={checkpoint?.status || "IDLE"} />
            </div>
            {loading ? <LoadingSpinner /> : checkpoint ? (
              <div>
                {[
                  { label: "Pipeline Name",        val: checkpoint.pipeline_name },
                  { label: "Status",               val: checkpoint.status },
                  { label: "Last Watermark",       val: checkpoint.last_watermark ? fmtDate(checkpoint.last_watermark) : "No runs yet" },
                  { label: "Last Source ID",       val: fmtNumber(checkpoint.last_source_id) },
                  { label: "Last Customer ID",     val: checkpoint.last_customer_id || "—" },
                  { label: "Last Run ID",          val: checkpoint.last_run_id || "—" },
                  { label: "Current Batch Offset", val: checkpoint.batch_offset },
                  { label: "Total Records Committed", val: fmtNumber(checkpoint.total_records_committed) },
                  { label: "Updated At",           val: fmtDate(checkpoint.updated_at) },
                ].map(({ label, val }) => (
                  <div key={label} className="d-flex justify-content-between align-items-center py-2"
                    style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                    <span style={{ color: "var(--text-muted)", fontSize: 12 }}>{label}</span>
                    <span style={{ color: "var(--text-primary)", fontSize: 13, fontWeight: 500, textAlign: "right", maxWidth: "60%", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{val}</span>
                  </div>
                ))}
              </div>
            ) : <EmptyState icon="bi-clock-history" message="No checkpoint found." />}
          </div>
        </div>
      </div>

      {/* Runs table */}
      <div className="ec-card">
        <div className="ec-card-header">
          <span className="ec-card-title">Execution History ({runs.length})</span>
          <button className="btn-outline-custom" onClick={load} style={{ fontSize: 12, padding: "4px 10px" }}>
            <i className="bi bi-arrow-clockwise" />
          </button>
        </div>
        {loading ? <LoadingSpinner /> : runs.length === 0 ? <EmptyState icon="bi-clock" message="No runs yet." /> : (
          <div style={{ overflowX: "auto" }}>
            <table className="ec-table">
              <thead><tr>
                <th>Run ID</th><th>Mode</th><th>Status</th>
                <th>Extracted</th><th>Loaded</th><th>Failed</th><th>Dupes</th>
                <th>Watermark After</th><th>Duration</th><th>Started</th><th>Message</th>
              </tr></thead>
              <tbody>
                {runs.map(run => (
                  <React.Fragment key={run.run_id}>
                    <tr onClick={() => setExpanded(expanded === run.run_id ? null : run.run_id)}
                      style={{ cursor: "pointer" }}>
                      <td><code style={{ fontSize: 11, color: "var(--cyan-400)" }}>{run.run_id}</code></td>
                      <td><span className="status-badge badge-idle" style={{ fontSize: 10 }}>{run.execution_mode}</span></td>
                      <td><StatusBadge status={run.status} /></td>
                      <td style={{ color: "var(--blue-400)" }}>{fmtNumber(run.records_extracted)}</td>
                      <td style={{ color: "var(--green-400)" }}>{fmtNumber(run.records_loaded)}</td>
                      <td style={{ color: run.records_failed > 0 ? "var(--red-400)" : "var(--text-muted)" }}>{fmtNumber(run.records_failed)}</td>
                      <td style={{ color: "var(--yellow-400)" }}>{fmtNumber(run.duplicates_removed)}</td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{run.watermark_after ? fmtDate(run.watermark_after) : "—"}</td>
                      <td style={{ color: "var(--text-muted)" }}>{fmtDuration(run.duration_ms)}</td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(run.started_at)}</td>
                      <td style={{ maxWidth: 220, fontSize: 11, color: "var(--text-muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {run.message || "—"}
                      </td>
                    </tr>
                    {expanded === run.run_id && run.details_json && (
                      <tr>
                        <td colSpan={11} style={{ background: "var(--navy-800)", padding: "14px 20px" }}>
                          <pre className="ec-mono" style={{ color: "var(--cyan-400)", margin: 0, fontSize: 11.5 }}>
                            {JSON.stringify(run.details_json, null, 2)}
                          </pre>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
