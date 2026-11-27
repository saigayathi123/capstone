import React, { useState, useEffect, useCallback } from "react";
import { fetchFailureLogs, fetchRecoverySummary } from "../api/client";
import { StatCard, SeverityBadge, StatusBadge, LoadingSpinner, EmptyState, fmtDate, fmtNumber } from "../components/shared";

const DEFAULT_FILTERS = { resolved: "", is_simulated: "", failure_type: "" };

export default function FailureDetection({ onRefreshKey }) {
  const [failures, setFailures]   = useState({ rows: [], total: 0 });
  const [summary, setSummary]     = useState(null);
  const [loading, setLoading]     = useState(true);
  const [offset, setOffset]       = useState(0);
  const [filters, setFilters]     = useState({ resolved: "", is_simulated: "", failure_type: "" });
  const [expanded, setExpanded]   = useState(null);
  const LIMIT = 20;

  const load = useCallback(async (off, f) => {
    setLoading(true);
    try {
      const params = { limit: LIMIT, offset: off };
      if (f.resolved !== "") params.resolved = f.resolved === "true";
      if (f.is_simulated !== "") params.is_simulated = f.is_simulated === "true";
      if (f.failure_type) params.failure_type = f.failure_type;

      const [fl, sum] = await Promise.all([fetchFailureLogs(params), fetchRecoverySummary()]);
      // The API returns a list; we simulate total from summary
      setFailures({ rows: fl.data, total: fl.data.length });
      setSummary(sum.data);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    setFilters(DEFAULT_FILTERS);
    setOffset(0);
    load(0, DEFAULT_FILTERS);
  }, [onRefreshKey, load]);

  const handleFilter = (key, val) => {
    const nf = { ...filters, [key]: val };
    setFilters(nf); setOffset(0); load(0, nf);
  };

  const FAILURE_TYPES = ["", "DB_CONNECTION_ERROR", "DB_TIMEOUT", "DB_INTEGRITY_ERROR", "DATA_VALIDATION", "INVALID_CSV", "STREAM_INTERRUPTED", "RESOURCE_EXHAUSTED", "UNKNOWN"];

  return (
    <div className="page-content">
      <div className="row g-3 mb-4">
        {[
          { val: summary?.total_failures, label: "Total Failures", icon: "bi-shield-exclamation", color: "var(--red-400)" },
          { val: summary?.unresolved_failures, label: "Unresolved", icon: "bi-exclamation-triangle-fill", color: "var(--orange-400)" },
          { val: summary?.resolved_failures, label: "Resolved", icon: "bi-shield-check", color: "var(--green-400)" },
          { val: summary?.simulated_failures, label: "Simulated", icon: "bi-lightning-charge", color: "var(--cyan-400)" },
        ].map(({ val, label, icon, color }) => (
          <div key={label} className="col-sm-6 col-xl-3">
            <StatCard value={fmtNumber(val ?? 0)} label={label} icon={icon} accentColor={color} loading={loading} />
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="ec-card mb-4">
        <div className="d-flex gap-3 flex-wrap align-items-center">
          <span style={{ fontSize: 12, color: "var(--text-muted)" }}>Filter:</span>
          <select className="ec-select" style={{ width: 160 }} value={filters.resolved}
            onChange={e => handleFilter("resolved", e.target.value)}>
            <option value="">All Status</option>
            <option value="false">Unresolved</option>
            <option value="true">Resolved</option>
          </select>
          <select className="ec-select" style={{ width: 160 }} value={filters.is_simulated}
            onChange={e => handleFilter("is_simulated", e.target.value)}>
            <option value="">All Sources</option>
            <option value="true">Simulated Only</option>
            <option value="false">Real Failures</option>
          </select>
          <select className="ec-select" style={{ width: 200 }} value={filters.failure_type}
            onChange={e => handleFilter("failure_type", e.target.value)}>
            {FAILURE_TYPES.map(t => <option key={t} value={t}>{t || "All Types"}</option>)}
          </select>
          <button className="btn-outline-custom" style={{ fontSize: 12 }}
            onClick={() => { setFilters(DEFAULT_FILTERS); setOffset(0); load(0, DEFAULT_FILTERS); }}>
            <i className="bi bi-x-lg" /> Clear
          </button>
        </div>
      </div>

      {/* Failure Log Table */}
      <div className="ec-card">
        <div className="ec-card-header">
          <span className="ec-card-title">Failure Logs ({failures.total})</span>
          <button className="btn-outline-custom" onClick={() => load(offset, filters)} style={{ fontSize: 12, padding: "4px 10px" }}>
            <i className="bi bi-arrow-clockwise" />
          </button>
        </div>
        {loading ? <LoadingSpinner /> : failures.rows.length === 0 ? <EmptyState icon="bi-shield-check" message="No failures detected." /> : (
          <>
            <div style={{ overflowX: "auto" }}>
              <table className="ec-table">
                <thead><tr>
                  <th>ID</th><th>Run ID</th><th>Type</th><th>Severity</th><th>Component</th>
                  <th>Simulated</th><th>Resolved</th><th>Detected At</th><th>Error</th>
                </tr></thead>
                <tbody>
                  {failures.rows.map(f => (
                    <React.Fragment key={f.id}>
                      <tr onClick={() => setExpanded(expanded === f.id ? null : f.id)} style={{ cursor: "pointer" }}>
                        <td style={{ color: "var(--text-muted)", fontSize: 11 }}>{f.id}</td>
                        <td><code style={{ fontSize: 10, color: "var(--text-muted)" }}>{f.run_id || "—"}</code></td>
                        <td><span className="status-badge badge-high" style={{ fontSize: 10 }}>{f.failure_type}</span></td>
                        <td><SeverityBadge severity={f.severity} /></td>
                        <td style={{ color: "var(--cyan-400)", fontSize: 12 }}>{f.component}</td>
                        <td><StatusBadge status={f.is_simulated ? "WARNING" : "IDLE"} /></td>
                        <td><StatusBadge status={f.resolved ? "SUCCESS" : "FAILED"} /></td>
                        <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(f.detected_at)}</td>
                        <td style={{ maxWidth: 260, fontSize: 12, color: "var(--orange-400)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={f.error_message}>
                          {f.error_message}
                        </td>
                      </tr>
                      {expanded === f.id && (
                        <tr>
                          <td colSpan={9} style={{ background: "var(--navy-800)", padding: "14px 20px" }}>
                            <div style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 8 }}>Stack Trace</div>
                            <pre className="ec-mono" style={{ color: "var(--red-400)", margin: 0, fontSize: 11, maxHeight: 240, overflow: "auto" }}>
                              {f.stack_trace || "(no stack trace)"}
                            </pre>
                            {f.resolved_at && (
                              <div style={{ marginTop: 10, fontSize: 12, color: "var(--green-400)" }}>
                                <i className="bi bi-check-circle me-1" /> Resolved at {fmtDate(f.resolved_at)}
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
