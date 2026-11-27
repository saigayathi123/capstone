import React from "react";

const PAGE_META = {
  "/": { title: "Dashboard", subtitle: "Pipeline health and system overview" },
  "/analytics": { title: "Analytics", subtitle: "Interactive pipeline performance charts" },
  "/data-sources": { title: "Data Sources", subtitle: "Upload CSV files and manage staged datasets" },
  "/incremental-processing": { title: "Incremental Processing", subtitle: "Run ETL with watermark-based extraction" },
  "/data-transformation": { title: "Data Transformation", subtitle: "Cleaned records and dead-letter queue" },
  "/failure-detection": { title: "Failure Detection", subtitle: "Automated error classification and monitoring" },
  "/automated-recovery": { title: "Automated Recovery", subtitle: "Self-healing retry history and checkpoint state" },
  "/failure-simulation": { title: "Failure Simulation", subtitle: "Inject controlled failure scenarios for testing" },
  "/logs": { title: "Pipeline Logs", subtitle: "Full execution history and error details" },
};

export default function Header({ pathname, dbConnected, onRefresh }) {
  const meta = PAGE_META[pathname] || { title: "PulseETL", subtitle: "" };

  return (
    <header className="top-header">
      <div style={{ flex: 1 }}>
        <div className="page-title">{meta.title}</div>
        {meta.subtitle && <div className="page-subtitle">{meta.subtitle}</div>}
      </div>

      {/* DB status pill */}
      <div className={`db-badge ${dbConnected ? "connected" : "disconnected"}`}>
        <span className="dot" />
        <span style={{ fontSize: 11.5, color: "var(--text-secondary)" }}>
          {dbConnected ? "PostgreSQL" : "DB Offline"}
        </span>
      </div>

      {/* Refresh */}
      <button
        className="btn-outline-custom"
        style={{ padding: "5px 12px", fontSize: 12 }}
        onClick={onRefresh}
        title="Refresh page data"
      >
        <i className="bi bi-arrow-clockwise" />
      </button>
    </header>
  );
}
