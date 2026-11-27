import React from "react";

export function StatCard({ value, label, icon, accentColor = "var(--blue-500)", accentBg, delta, loading }) {
  return (
    <div
      className="stat-card"
      style={{ "--accent-color": accentColor, "--accent-bg": accentBg || `${accentColor}22` }}
    >
      <div className="stat-icon">
        <i className={`bi ${icon}`} />
      </div>
      <div className="stat-value">
        {loading ? <span className="ec-spinner" style={{ width: 22, height: 22 }} /> : value}
      </div>
      <div className="stat-label">{label}</div>
      {delta && <div className="stat-delta" style={{ color: "var(--text-muted)" }}>{delta}</div>}
    </div>
  );
}

export function StatusBadge({ status }) {
  const map = {
    SUCCESS: ["badge-success", "bi-check-circle-fill", "SUCCESS"],
    PARTIAL_SUCCESS: ["badge-partial", "bi-exclamation-circle-fill", "PARTIAL"],
    FAILED: ["badge-failed", "bi-x-circle-fill", "FAILED"],
    RUNNING: ["badge-running", "bi-circle-fill", "RUNNING"],
    IDLE: ["badge-idle", "bi-dash-circle", "IDLE"],
    RECOVERED: ["badge-success", "bi-shield-check", "RECOVERED"],
    RETRYING: ["badge-warning", "bi-arrow-repeat", "RETRYING"],
    EXHAUSTED: ["badge-failed", "bi-x-octagon-fill", "EXHAUSTED"],
    RECOVERING: ["badge-warning", "bi-heart-pulse-fill", "RECOVERING"],
    DETECTED: ["badge-high", "bi-exclamation-triangle-fill", "DETECTED"],
    PENDING: ["badge-idle", "bi-hourglass-split", "PENDING"],
    PROCESSED: ["badge-success", "bi-check2-all", "PROCESSED"],
    QUARANTINED: ["badge-failed", "bi-slash-circle", "QUARANTINED"],
  };
  const [cls, ico, label] = map[status?.toUpperCase?.()] || ["badge-idle", "bi-question-circle", status || "—"];
  return (
    <span className={`status-badge ${cls}`}>
      <i className={`bi ${ico}`} style={{ fontSize: 10 }} />
      {label}
    </span>
  );
}

export function SeverityBadge({ severity }) {
  const map = {
    CRITICAL: "badge-critical",
    HIGH:     "badge-high",
    MEDIUM:   "badge-medium",
    LOW:      "badge-low",
  };
  return (
    <span className={`status-badge ${map[severity] || "badge-idle"}`}>
      {severity}
    </span>
  );
}

export function LoadingSpinner({ text = "Loading…" }) {
  return (
    <div className="d-flex align-items-center gap-2 py-3" style={{ color: "var(--text-muted)", fontSize: 13 }}>
      <span className="ec-spinner" />
      {text}
    </div>
  );
}

export function EmptyState({ icon = "bi-inbox", message = "No data available." }) {
  return (
    <div className="empty-state">
      <div><i className={`bi ${icon}`} /></div>
      <p>{message}</p>
    </div>
  );
}

export function Alert({ type = "info", children, onClose }) {
  const cls = { info: "ec-alert-info", success: "ec-alert-success", error: "ec-alert-error", warning: "ec-alert-warning" };
  const ico = { info: "bi-info-circle-fill", success: "bi-check-circle-fill", error: "bi-x-circle-fill", warning: "bi-exclamation-triangle-fill" };
  return (
    <div className={`ec-alert ${cls[type]}`} style={{ marginBottom: 14 }}>
      <i className={`bi ${ico[type]}`} style={{ flexShrink: 0, marginTop: 1 }} />
      <div style={{ flex: 1 }}>{children}</div>
      {onClose && (
        <button onClick={onClose} style={{ background: "none", border: "none", color: "inherit", cursor: "pointer", padding: 0, fontSize: 14 }}>
          <i className="bi bi-x" />
        </button>
      )}
    </div>
  );
}

export function Pagination({ total, limit, offset, onPageChange }) {
  const totalPages = Math.ceil(total / limit);
  const currentPage = Math.floor(offset / limit) + 1;
  if (totalPages <= 1) return null;
  return (
    <div className="d-flex align-items-center justify-content-between mt-3">
      <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
        Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
      </span>
      <div className="ec-pagination">
        <button className="ec-page-btn" disabled={currentPage === 1} onClick={() => onPageChange(offset - limit)}>
          <i className="bi bi-chevron-left" />
        </button>
        <span style={{ fontSize: 12, color: "var(--text-secondary)", padding: "0 8px" }}>{currentPage} / {totalPages}</span>
        <button className="ec-page-btn" disabled={currentPage === totalPages} onClick={() => onPageChange(offset + limit)}>
          <i className="bi bi-chevron-right" />
        </button>
      </div>
    </div>
  );
}

export function fmtDate(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
  } catch { return iso; }
}

export function fmtDuration(ms) {
  if (ms == null) return "—";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}

export function fmtNumber(n) {
  if (n == null) return "—";
  return Number(n).toLocaleString();
}
