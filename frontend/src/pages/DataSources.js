import React, { useState, useEffect, useCallback, useRef } from "react";
import { fetchSamples, loadSample, uploadCsv, fetchDatasets, fetchPreview, deleteDataset } from "../api/client";
import { StatusBadge, LoadingSpinner, Alert, Pagination, EmptyState, fmtDate, fmtNumber } from "../components/shared";

export default function DataSources({ onRefreshKey }) {
  const [samples, setSamples]       = useState([]);
  const [datasets, setDatasets]     = useState([]);
  const [preview, setPreview]       = useState(null);
  const [selFile, setSelFile]       = useState(null);
  const [offset, setOffset]         = useState(0);
  const [loading, setLoading]       = useState(true);
  const [previewLoad, setPreviewLoad] = useState(false);
  const [actionLoading, setActionLoading] = useState({});
  const [alert, setAlert]           = useState(null);
  const [uploadPct, setUploadPct]   = useState(0);
  const fileRef = useRef();
  const LIMIT = 20;

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [s, d] = await Promise.all([fetchSamples(), fetchDatasets()]);
      setSamples(s.data); setDatasets(d.data);
    } catch (e) { setAlert({ type: "error", msg: e.message }); }
    finally { setLoading(false); }
  }, []);

  const loadPreview = useCallback(async (sourceFile, off = 0) => {
    setPreviewLoad(true);
    try {
      const r = await fetchPreview({ source_file: sourceFile, limit: LIMIT, offset: off });
      setPreview(r.data); setOffset(off);
    } catch (e) { setAlert({ type: "error", msg: e.message }); }
    finally { setPreviewLoad(false); }
  }, []);

  useEffect(() => { loadAll(); }, [loadAll, onRefreshKey]);
  useEffect(() => { if (selFile) loadPreview(selFile, 0); }, [selFile, loadPreview]);

  const handleLoadSample = async (filename) => {
    setActionLoading(p => ({ ...p, [filename]: true }));
    setAlert(null);
    try {
      const r = await loadSample(filename);
      setAlert({ type: "success", msg: r.data.message });
      await loadAll();
      setSelFile(filename);
    } catch (e) { setAlert({ type: "error", msg: e.response?.data?.detail || e.message }); }
    finally { setActionLoading(p => ({ ...p, [filename]: false })); }
  };

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAlert(null); setUploadPct(10);
    const fd = new FormData();
    fd.append("file", file);
    try {
      setUploadPct(40);
      const r = await uploadCsv(fd);
      setUploadPct(100);
      setAlert({ type: "success", msg: r.data.message });
      await loadAll();
      setSelFile(r.data.source_file);
      setTimeout(() => setUploadPct(0), 1200);
    } catch (e) {
      setAlert({ type: "error", msg: e.response?.data?.detail || e.message });
      setUploadPct(0);
    }
    fileRef.current.value = "";
  };

  const handleDelete = async (sourceFile) => {
    if (!window.confirm(`Delete all staged rows for "${sourceFile}"?`)) return;
    setActionLoading(p => ({ ...p, [`del_${sourceFile}`]: true }));
    try {
      await deleteDataset(sourceFile);
      setAlert({ type: "success", msg: `Deleted staged rows for "${sourceFile}".` });
      if (selFile === sourceFile) { setSelFile(null); setPreview(null); }
      await loadAll();
    } catch (e) { setAlert({ type: "error", msg: e.response?.data?.detail || e.message }); }
    finally { setActionLoading(p => ({ ...p, [`del_${sourceFile}`]: false })); }
  };

  return (
    <div className="page-content">
      {alert && <Alert type={alert.type} onClose={() => setAlert(null)}>{alert.msg}</Alert>}

      <div className="row g-3 mb-4">
        {/* Sample Datasets */}
        <div className="col-lg-5">
          <div className="ec-card h-100">
            <div className="ec-card-header">
              <span className="ec-card-title"><i className="bi bi-collection me-2" />Sample Datasets</span>
            </div>
            {loading ? <LoadingSpinner /> : samples.length === 0 ? <EmptyState icon="bi-file-earmark-x" message="No sample files found in data/samples/" /> : (
              <div className="d-flex flex-column gap-2">
                {samples.map(s => (
                  <div key={s.filename} className="d-flex align-items-center gap-3 p-3"
                    style={{ background: "var(--navy-800)", borderRadius: 8, border: "1px solid var(--border-subtle)" }}>
                    <i className="bi bi-filetype-csv" style={{ fontSize: 22, color: "var(--green-400)", flexShrink: 0 }} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 13, color: "var(--text-primary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{s.filename}</div>
                      <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 2 }}>
                        {fmtNumber(s.row_count)} rows · {s.columns.length} cols · {(s.size_bytes / 1024).toFixed(1)} KB
                      </div>
                    </div>
                    <button className="btn-primary-custom" style={{ padding: "5px 12px", fontSize: 12, flexShrink: 0 }}
                      onClick={() => handleLoadSample(s.filename)}
                      disabled={actionLoading[s.filename]}>
                      {actionLoading[s.filename] ? <span className="ec-spinner" style={{ width: 14, height: 14 }} /> : <i className="bi bi-cloud-download" />}
                      Load
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Upload + Dataset list */}
        <div className="col-lg-7">
          <div className="ec-card mb-3">
            <div className="ec-card-header">
              <span className="ec-card-title"><i className="bi bi-upload me-2" />Upload CSV</span>
            </div>
            <div className="d-flex gap-3 align-items-center flex-wrap">
              <label style={{
                display: "flex", alignItems: "center", gap: 8, padding: "9px 18px",
                background: "var(--navy-800)", border: "2px dashed var(--border-medium)",
                borderRadius: 8, cursor: "pointer", color: "var(--text-secondary)",
                fontSize: 13, flex: 1, minWidth: 200,
              }}>
                <i className="bi bi-cloud-arrow-up" style={{ fontSize: 18, color: "var(--blue-400)" }} />
                <span>Click to choose a .csv file</span>
                <input ref={fileRef} type="file" accept=".csv" onChange={handleUpload} style={{ display: "none" }} />
              </label>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                Must include <code style={{ color: "var(--cyan-400)" }}>customer_id</code> column
              </div>
            </div>
            {uploadPct > 0 && (
              <div className="mt-3">
                <div className="ec-progress">
                  <div className="ec-progress-bar" style={{ width: `${uploadPct}%`, background: "var(--blue-500)" }} />
                </div>
                <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 4 }}>Uploading and staging…</div>
              </div>
            )}
          </div>

          <div className="ec-card">
            <div className="ec-card-header">
              <span className="ec-card-title"><i className="bi bi-layers me-2" />Staged Datasets</span>
              <button className="btn-outline-custom" onClick={loadAll} style={{ fontSize: 12, padding: "4px 10px" }}>
                <i className="bi bi-arrow-clockwise" />
              </button>
            </div>
            {loading ? <LoadingSpinner /> : datasets.length === 0 ? <EmptyState icon="bi-database-x" message="No staged datasets. Load a sample or upload a file." /> : (
              <div style={{ overflowX: "auto" }}>
                <table className="ec-table">
                  <thead><tr>
                    <th>Source File</th><th>Rows</th><th>Pending</th><th>Processed</th><th>Quarantined</th><th>Loaded</th><th>Actions</th>
                  </tr></thead>
                  <tbody>
                    {datasets.map(d => (
                      <tr key={d.source_file} style={{ cursor: "pointer" }}
                        onClick={() => setSelFile(d.source_file)}>
                        <td>
                          <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                            {selFile === d.source_file && <i className="bi bi-caret-right-fill" style={{ color: "var(--blue-400)", fontSize: 10 }} />}
                            <span style={{ color: selFile === d.source_file ? "var(--blue-400)" : "var(--text-primary)", fontSize: 12.5, fontWeight: 500 }}>
                              {d.source_file}
                            </span>
                          </div>
                        </td>
                        <td>{fmtNumber(d.total_rows)}</td>
                        <td><span style={{ color: "var(--yellow-400)" }}>{d.pending_rows}</span></td>
                        <td><span style={{ color: "var(--green-400)" }}>{d.processed_rows}</span></td>
                        <td><span style={{ color: "var(--red-400)" }}>{d.quarantined_rows}</span></td>
                        <td>{fmtDate(d.latest_ingested_at)}</td>
                        <td onClick={e => e.stopPropagation()}>
                          <button className="btn-danger-custom" style={{ padding: "3px 10px", fontSize: 11 }}
                            onClick={() => handleDelete(d.source_file)}
                            disabled={actionLoading[`del_${d.source_file}`]}>
                            <i className="bi bi-trash3" /> Delete
                          </button>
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

      {/* Preview */}
      {selFile && (
        <div className="ec-card">
          <div className="ec-card-header">
            <span className="ec-card-title">
              <i className="bi bi-eye me-2" />Preview — <span style={{ color: "var(--cyan-400)" }}>{selFile}</span>
            </span>
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
              {preview ? `${fmtNumber(preview.total_rows)} total rows` : ""}
            </span>
          </div>
          {previewLoad ? <LoadingSpinner /> : preview && preview.records.length > 0 ? (
            <>
              <div style={{ overflowX: "auto" }}>
                <table className="ec-table">
                  <thead><tr>
                    {preview.columns.map(c => <th key={c}>{c}</th>)}
                  </tr></thead>
                  <tbody>
                    {preview.records.map(row => (
                      <tr key={row.id}>
                        <td><code style={{ fontSize: 11, color: "var(--text-muted)" }}>{row.id}</code></td>
                        <td style={{ maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{row.source_file}</td>
                        <td style={{ color: "var(--cyan-400)" }}>{row.customer_id}</td>
                        <td>{row.full_name}</td>
                        <td style={{ maxWidth: 160 }}>{row.email}</td>
                        <td>{row.phone}</td>
                        <td>{row.country}</td>
                        <td>{row.segment}</td>
                        <td>{row.total_spend_raw}</td>
                        <td>{row.status}</td>
                        <td style={{ maxWidth: 120 }}>{row.updated_at_raw}</td>
                        <td><StatusBadge status={row.processed_status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination total={preview.total_rows} limit={LIMIT} offset={offset}
                onPageChange={off => loadPreview(selFile, off)} />
            </>
          ) : <EmptyState icon="bi-table" message="No rows in this dataset." />}
        </div>
      )}
    </div>
  );
}
