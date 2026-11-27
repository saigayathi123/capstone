import React, { useState, useEffect, useCallback } from "react";
import { fetchTargetData, fetchDeadLetter } from "../api/client";
import { StatCard, StatusBadge, LoadingSpinner, EmptyState, Pagination, fmtDate, fmtNumber } from "../components/shared";

export default function DataTransformation({ onRefreshKey }) {
  const [target, setTarget]   = useState({ records: [], total_rows: 0 });
  const [dlq, setDlq]         = useState({ records: [], total_rows: 0 });
  const [loading, setLoading] = useState(true);
  const [tOffset, setTOffset] = useState(0);
  const [dOffset, setDOffset] = useState(0);
  const [search, setSearch]   = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const LIMIT = 15;

  const load = useCallback(async (tOff, dOff, s) => {
    setLoading(true);
    try {
      const [t, d] = await Promise.all([
        fetchTargetData({ limit: LIMIT, offset: tOff, search: s || undefined }),
        fetchDeadLetter({ limit: LIMIT, offset: dOff }),
      ]);
      setTarget(t.data); setDlq(d.data);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    setTOffset(0);
    setDOffset(0);
    setSearch("");
    setAppliedSearch("");
  }, [onRefreshKey]);

  useEffect(() => {
    load(tOffset, dOffset, appliedSearch);
  }, [onRefreshKey, tOffset, dOffset, appliedSearch, load]);

  const handleSearch = (e) => {
    e.preventDefault();
    setTOffset(0);
    setAppliedSearch(search);
  };

  return (
    <div className="page-content">
      <div className="row g-3 mb-4">
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(target.total_rows)} label="Cleaned Records in Target" icon="bi-check2-all" accentColor="var(--green-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={fmtNumber(dlq.total_rows)} label="Dead-Letter Records" icon="bi-slash-circle" accentColor="var(--red-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={target.total_rows + dlq.total_rows > 0
            ? `${Math.round((target.total_rows / (target.total_rows + dlq.total_rows)) * 100)}%` : "—"}
            label="Validation Pass Rate" icon="bi-shield-check" accentColor="var(--blue-400)" loading={loading} />
        </div>
        <div className="col-sm-6 col-xl-3">
          <StatCard value={dlq.records?.filter?.(r => r.reprocessed)?.length ?? 0} label="Dead-Letter Reprocessed" icon="bi-arrow-repeat" accentColor="var(--cyan-400)" loading={loading} />
        </div>
      </div>

      {/* Target data */}
      <div className="ec-card mb-4">
        <div className="ec-card-header">
          <span className="ec-card-title"><i className="bi bi-table me-2" />Cleaned Target Records</span>
          <form onSubmit={handleSearch} className="d-flex gap-2">
            <input className="ec-input" style={{ width: 200 }} placeholder="Search name / email / ID…"
              value={search} onChange={e => setSearch(e.target.value)} />
            <button type="submit" className="btn-primary-custom" style={{ padding: "7px 14px" }}>
              <i className="bi bi-search" />
            </button>
          </form>
        </div>
        {loading ? <LoadingSpinner /> : target.records.length === 0 ? <EmptyState icon="bi-table" message="No target records yet. Run a pipeline to load data." /> : (
          <>
            <div style={{ overflowX: "auto" }}>
              <table className="ec-table">
                <thead><tr>
                  <th>Customer ID</th><th>Full Name</th><th>Email</th><th>Phone</th>
                  <th>Country</th><th>Segment</th><th>Total Spend</th><th>Status</th>
                  <th>Source File</th><th>Updated</th>
                </tr></thead>
                <tbody>
                  {target.records.map(r => (
                    <tr key={r.id}>
                      <td><code style={{ fontSize: 11, color: "var(--cyan-400)" }}>{r.customer_id}</code></td>
                      <td style={{ fontWeight: 500 }}>{r.full_name}</td>
                      <td style={{ fontSize: 12 }}>{r.email}</td>
                      <td style={{ fontSize: 12, color: "var(--text-muted)" }}>{r.phone || "—"}</td>
                      <td>{r.country}</td>
                      <td><span className="status-badge badge-idle" style={{ fontSize: 10 }}>{r.segment}</span></td>
                      <td style={{ color: "var(--green-400)", fontWeight: 600 }}>${Number(r.total_spend).toLocaleString("en-US", { minimumFractionDigits: 2 })}</td>
                      <td><StatusBadge status={r.status?.toUpperCase() === "ACTIVE" ? "SUCCESS" : "IDLE"} /></td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)", maxWidth: 150, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.source_file}</td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(r.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={target.total_rows} limit={LIMIT} offset={tOffset} onPageChange={o => { setTOffset(o); }} />
          </>
        )}
      </div>

      {/* Dead-letter */}
      <div className="ec-card">
        <div className="ec-card-header">
          <span className="ec-card-title"><i className="bi bi-exclamation-octagon me-2" style={{ color: "var(--red-400)" }} />Dead-Letter Queue</span>
          <span style={{ fontSize: 12, color: "var(--text-muted)" }}>Quarantined records that failed validation</span>
        </div>
        {loading ? <LoadingSpinner /> : dlq.records.length === 0 ? <EmptyState icon="bi-shield-check" message="No quarantined records. All rows passed validation!" /> : (
          <>
            <div style={{ overflowX: "auto" }}>
              <table className="ec-table">
                <thead><tr>
                  <th>ID</th><th>Run ID</th><th>Customer ID</th><th>Source File</th>
                  <th>Validation Errors</th><th>Reprocessed</th><th>Quarantined At</th>
                </tr></thead>
                <tbody>
                  {dlq.records.map(r => (
                    <tr key={r.id}>
                      <td style={{ color: "var(--text-muted)", fontSize: 11 }}>{r.id}</td>
                      <td><code style={{ fontSize: 10, color: "var(--text-muted)" }}>{r.run_id || "—"}</code></td>
                      <td style={{ color: "var(--red-400)", fontSize: 12 }}>{r.customer_id || "—"}</td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{r.source_file || "—"}</td>
                      <td style={{ maxWidth: 320, fontSize: 12, color: "var(--orange-400)" }}>
                        <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.validation_errors}>
                          {r.validation_errors}
                        </div>
                      </td>
                      <td><StatusBadge status={r.reprocessed ? "PROCESSED" : "PENDING"} /></td>
                      <td style={{ fontSize: 11, color: "var(--text-muted)" }}>{fmtDate(r.quarantined_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={dlq.total_rows} limit={LIMIT} offset={dOffset} onPageChange={o => setDOffset(o)} />
          </>
        )}
      </div>
    </div>
  );
}
