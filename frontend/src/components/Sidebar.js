import React from "react";
import { NavLink, useLocation } from "react-router-dom";

const NAV_GROUPS = [
  {
    label: "Overview",
    items: [
      { to: "/", icon: "bi-speedometer2", label: "Dashboard", exact: true },
      { to: "/analytics", icon: "bi-bar-chart-line", label: "Analytics" },
    ],
  },
  {
    label: "Data Pipeline",
    items: [
      { to: "/data-sources", icon: "bi-database-add", label: "Data Sources" },
      { to: "/incremental-processing", icon: "bi-arrow-repeat", label: "Incremental Processing" },
      { to: "/data-transformation", icon: "bi-funnel", label: "Data Transformation" },
    ],
  },
  {
    label: "Reliability",
    items: [
      { to: "/failure-detection", icon: "bi-shield-exclamation", label: "Failure Detection" },
      { to: "/automated-recovery", icon: "bi-heart-pulse", label: "Automated Recovery" },
      { to: "/failure-simulation", icon: "bi-lightning-charge", label: "Failure Simulation" },
    ],
  },
  {
    label: "Observability",
    items: [
      { to: "/logs", icon: "bi-terminal", label: "Pipeline Logs" },
    ],
  },
];

export default function Sidebar({ dbConnected }) {
  const location = useLocation();

  const isActive = (to, exact) =>
    exact ? location.pathname === to : location.pathname.startsWith(to);

  return (
    <aside className="sidebar">
      {/* Brand */}
      <div className="sidebar-brand">
        <div className="d-flex align-items-center gap-2">
          <div className="brand-icon">
            <i className="bi bi-hdd-network-fill" />
          </div>
          <div>
            <div className="brand-name">PulseETL</div>
            <div className="brand-sub">Incremental Pipeline</div>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="sidebar-nav">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="sidebar-section-label">{group.label}</div>
            {group.items.map(({ to, icon, label, exact }) => (
              <NavLink
                key={to}
                to={to}
                className={`nav-item ${isActive(to, exact) ? "active" : ""}`}
                end={exact}
              >
                <i className={`bi ${icon}`} />
                {label}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="sidebar-footer">
        <div className="d-flex align-items-center gap-2">
          <span
            style={{
              width: 8, height: 8, borderRadius: "50%",
              background: dbConnected ? "var(--green-400)" : "var(--red-400)",
              display: "inline-block",
              boxShadow: dbConnected ? "0 0 6px var(--green-400)" : "none",
            }}
          />
          <span>{dbConnected ? "PostgreSQL Connected" : "DB Disconnected"}</span>
        </div>
        <div style={{ marginTop: 6, opacity: 0.5 }}>v0.1.0 · FastAPI + React</div>
      </div>
    </aside>
  );
}
