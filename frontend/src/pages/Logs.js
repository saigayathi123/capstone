import React, { useState, useEffect, useCallback } from "react";
import { fetchPipelineRuns } from "../api/client";
import { StatCard, LoadingSpinner, EmptyState, Pagination, fmtDate, fmtDuration, fmtNumber } from "../components/shared";

export default function Logs({ refreshKey }) {
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [modeFilter, setModeFilter] = useState("ALL");
  const [expandedRow, setExpandedRow] = useState(null);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = { limit: 100 };
      if (statusFilter !== "ALL") params.status = statusFilter;
      const response = await fetchPipelineRuns(params);
      if (!Array.isArray(response.data)) {
        throw new Error("Invalid pipeline runs response from API.");
      }
      setRuns(response.data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => { load(); }, [load, refreshKey]);
  useEffect(() => { setPage(1); }, [statusFilter, modeFilter]);

  const filtered = runs.filter(r => {
    if (modeFilter !== "ALL" && r.mode !== modeFilter) return false;
    return true;
  });

  const totalPages = Math.ceil(filtered.length / pageSize);
  const paged = filtered.slice((page - 1) * pageSize, page * pageSize);

  const stats = {
    total: runs.length,
    success: runs.filter(r => r.status === "SUCCESS").length,
    failed: runs.filter(r => r.status === "FAILED").length,
    partial: runs.filter(r => r.status === "PARTIAL_SUCCESS").length,
  };

  const toggleRow = (id) => setExpandedRow(prev => prev === id ? null : id);

  const getStatusClass = (s) => {
    if (s === "SUCCESS") return "success";
    if (s === "FAILED") return "danger";
    if (s === "PARTIAL_SUCCESS") return "warning";
    if (s === "RUNNING") return "primary";
    return "secondary";
  };

  return (
    <div className="page-content">
      {/* KPI Row */}
      <div className="stats-grid">
        <StatCard label="Total Runs" value={fmtNumber(stats.total)} icon="bi-list-ul" color="primary" />
        <StatCard label="Successful" value={fmtNumber(stats.success)} icon="bi-check-circle" color="success" />
        <StatCard label="Failed" value={fmtNumber(stats.failed)} icon="bi-x-circle" color="danger" />
        <StatCard label="Partial Success" value={fmtNumber(stats.partial)} icon="bi-exclamation-circle" color="warning" />
      </div>

      {/* Filters */}
      <div className="card mb-4">
        <div className="card-body d-flex flex-wrap gap-3 align-items-center">
          <div className="d-flex align-items-center gap-2">
            <label className="text-muted small mb-0">Status:</label>
            <select className="form-select form-select-sm" style={{ width: 160 }} value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
              <option value="ALL">All Statuses</option>
              <option value="SUCCESS">Success</option>
              <option value="FAILED">Failed</option>
              <option value="PARTIAL_SUCCESS">Partial Success</option>
              <option value="RUNNING">Running</option>
            </select>
          </div>
          <div className="d-flex align-items-center gap-2">
            <label className="text-muted small mb-0">Mode:</label>
            <select className="form-select form-select-sm" style={{ width: 160 }} value={modeFilter} onChange={e => setModeFilter(e.target.value)}>
              <option value="ALL">All Modes</option>
              <option value="INCREMENTAL">Incremental</option>
              <option value="FULL">Full Load</option>
            </select>
          </div>
          <div className="ms-auto">
            <button className="btn btn-sm btn-outline-primary" onClick={load} disabled={loading}>
              <i className="bi bi-arrow-clockwise me-1" />Refresh
            </button>
          </div>
          <span className="text-muted small">Showing {filtered.length} of {runs.length} runs</span>
        </div>
      </div>

      {error && (
        <div className="alert alert-danger d-flex align-items-center gap-2">
          <i className="bi bi-exclamation-triangle-fill" />
          {error}
        </div>
      )}

      {/* Logs Table */}
      <div className="card">
        <div className="card-header d-flex align-items-center justify-content-between">
          <div className="d-flex align-items-center gap-2">
            <i className="bi bi-journal-text text-primary" />
            <span className="fw-semibold">Pipeline Execution Log</span>
          </div>
          <span className="badge bg-primary">{filtered.length} entries</span>
        </div>
        <div className="card-body p-0">
          {loading ? (
            <LoadingSpinner message="Loading execution logs..." />
          ) : filtered.length === 0 ? (
            <EmptyState icon="bi-journal-text" message="No execution logs found" sub="Run the pipeline to generate log entries" />
          ) : (
            <>
              <div className="table-responsive">
                <table className="table table-hover mb-0">
                  <thead>
                    <tr>
                      <th style={{ width: 32 }}></th>
                      <th>Run ID</th>
                      <th>Mode</th>
                      <th>Status</th>
                      <th>Extracted</th>
                      <th>Loaded</th>
                      <th>Failed</th>
                      <th>Dupes</th>
                      <th>Duration</th>
                      <th>Started</th>
                      <th>Message</th>
                    </tr>
                  </thead>
                  <tbody>
                    {paged.map(run => (
                      <React.Fragment key={run.id}>
                        <tr
                          className={expandedRow === run.id ? "table-active" : ""}
                          style={{ cursor: "pointer" }}
                          onClick={() => toggleRow(run.id)}
                        >
                          <td>
                            <i className={`bi bi-chevron-${expandedRow === run.id ? "down" : "right"} text-muted small`} />
                          </td>
                          <td>
                            <code className="text-primary" style={{ fontSize: "0.75rem" }}>#{run.id}</code>
                          </td>
                          <td>
                            <span className={`badge bg-${run.mode === "INCREMENTAL" ? "info" : "secondary"}`}>
                              {run.mode || "—"}
                            </span>
                          </td>
                          <td>
                            <span className={`badge bg-${getStatusClass(run.status)}`}>
                              {run.status}
                            </span>
                          </td>
                          <td>{fmtNumber(run.records_extracted ?? 0)}</td>
                          <td className="text-success fw-semibold">{fmtNumber(run.records_loaded ?? 0)}</td>
                          <td className={run.records_failed > 0 ? "text-danger fw-semibold" : ""}>
                            {fmtNumber(run.records_failed ?? 0)}
                          </td>
                          <td className="text-warning">{fmtNumber(run.duplicates_removed ?? 0)}</td>
                          <td className="text-muted small">{fmtDuration(run.duration_seconds)}</td>
                          <td className="text-muted small">{fmtDate(run.started_at)}</td>
                          <td style={{ maxWidth: 220 }}>
                            <span className="text-muted small text-truncate d-block" style={{ maxWidth: 220 }} title={run.error_message || run.message}>
                              {run.error_message || run.message || "—"}
                            </span>
                          </td>
                        </tr>
                        {expandedRow === run.id && (
                          <tr>
                            <td colSpan={11} style={{ background: "var(--navy-900)" }}>
                              <div className="p-3">
                                <div className="row g-3">
                                  <div className="col-md-6">
                                    <p className="small text-muted mb-1 fw-semibold">RUN DETAILS</p>
                                    <table className="table table-sm mb-0" style={{ fontSize: "0.78rem" }}>
                                      <tbody>
                                        <tr><td className="text-muted">Run ID</td><td>#{run.id}</td></tr>
                                        <tr><td className="text-muted">Mode</td><td>{run.mode}</td></tr>
                                        <tr><td className="text-muted">Status</td><td><span className={`badge bg-${getStatusClass(run.status)}`}>{run.status}</span></td></tr>
                                        <tr><td className="text-muted">Started</td><td>{fmtDate(run.started_at)}</td></tr>
                                        <tr><td className="text-muted">Completed</td><td>{fmtDate(run.completed_at)}</td></tr>
                                        <tr><td className="text-muted">Duration</td><td>{fmtDuration(run.duration_seconds)}</td></tr>
                                        <tr><td className="text-muted">Watermark Used</td><td>{run.watermark_used || "—"}</td></tr>
                                        <tr><td className="text-muted">New Watermark</td><td>{run.new_watermark || "—"}</td></tr>
                                      </tbody>
                                    </table>
                                  </div>
                                  <div className="col-md-6">
                                    <p className="small text-muted mb-1 fw-semibold">RECORD COUNTS</p>
                                    <table className="table table-sm mb-0" style={{ fontSize: "0.78rem" }}>
                                      <tbody>
                                        <tr><td className="text-muted">Extracted</td><td>{fmtNumber(run.records_extracted)}</td></tr>
                                        <tr><td className="text-muted">Loaded</td><td className="text-success">{fmtNumber(run.records_loaded)}</td></tr>
                                        <tr><td className="text-muted">Failed</td><td className={run.records_failed > 0 ? "text-danger" : ""}>{fmtNumber(run.records_failed)}</td></tr>
                                        <tr><td className="text-muted">Duplicates Removed</td><td className="text-warning">{fmtNumber(run.duplicates_removed)}</td></tr>
                                      </tbody>
                                    </table>
                                    {run.error_message && (
                                      <div className="mt-2">
                                        <p className="small text-muted mb-1 fw-semibold">ERROR MESSAGE</p>
                                        <div className="p-2 rounded" style={{ background: "rgba(239,68,68,0.1)", border: "1px solid rgba(239,68,68,0.3)", fontSize: "0.75rem", color: "var(--danger)" }}>
                                          {run.error_message}
                                        </div>
                                      </div>
                                    )}
                                  </div>
                                  {run.details_json && (
                                    <div className="col-12">
                                      <p className="small text-muted mb-1 fw-semibold">RAW DETAILS (JSON)</p>
                                      <pre style={{
                                        background: "var(--navy-800)",
                                        border: "1px solid var(--border-color)",
                                        borderRadius: 6,
                                        padding: "0.75rem",
                                        fontSize: "0.72rem",
                                        color: "var(--text-secondary)",
                                        maxHeight: 220,
                                        overflowY: "auto",
                                        margin: 0,
                                      }}>
                                        {typeof run.details_json === "string"
                                          ? (() => { try { return JSON.stringify(JSON.parse(run.details_json), null, 2); } catch { return run.details_json; } })()
                                          : JSON.stringify(run.details_json, null, 2)}
                                      </pre>
                                    </div>
                                  )}
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="p-3 border-top d-flex align-items-center justify-content-between">
                <span className="text-muted small">Page {page} of {totalPages || 1}</span>
                <Pagination page={page} totalPages={totalPages} onPageChange={setPage} />
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
