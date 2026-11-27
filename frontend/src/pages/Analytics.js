import React, { useState, useEffect, useCallback } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  ArcElement,
  Tooltip,
  Legend,
  Filler,
} from "chart.js";
import { Line, Bar, Doughnut } from "react-chartjs-2";
import { fetchPipelineRuns, fetchRecoverySummary, fetchFailureLogs } from "../api/client";
import { StatCard, LoadingSpinner, EmptyState, fmtNumber, fmtDate, fmtDuration } from "../components/shared";

ChartJS.register(
  CategoryScale, LinearScale, PointElement, LineElement,
  BarElement, ArcElement, Tooltip, Legend, Filler
);

const CHART_COLORS = {
  primary: "rgba(99,179,237,1)",
  primaryFill: "rgba(99,179,237,0.15)",
  success: "rgba(52,211,153,1)",
  successFill: "rgba(52,211,153,0.15)",
  danger: "rgba(248,113,113,1)",
  dangerFill: "rgba(248,113,113,0.15)",
  warning: "rgba(251,191,36,1)",
  warningFill: "rgba(251,191,36,0.15)",
  info: "rgba(167,139,250,1)",
  infoFill: "rgba(167,139,250,0.15)",
  grid: "rgba(148,163,184,0.08)",
  ticks: "rgba(148,163,184,0.7)",
};

const baseChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      labels: { color: CHART_COLORS.ticks, padding: 16, font: { size: 11 } },
    },
    tooltip: {
      backgroundColor: "rgba(15,23,42,0.95)",
      titleColor: "#e2e8f0",
      bodyColor: "#94a3b8",
      borderColor: "rgba(99,179,237,0.3)",
      borderWidth: 1,
    },
  },
  scales: {
    x: {
      grid: { color: CHART_COLORS.grid },
      ticks: { color: CHART_COLORS.ticks, font: { size: 10 }, maxTicksLimit: 10 },
    },
    y: {
      grid: { color: CHART_COLORS.grid },
      ticks: { color: CHART_COLORS.ticks, font: { size: 10 } },
      beginAtZero: true,
    },
  },
};

const doughnutOptions = {
  responsive: true,
  maintainAspectRatio: false,
  cutout: "65%",
  plugins: {
    legend: {
      position: "bottom",
      labels: { color: CHART_COLORS.ticks, padding: 14, font: { size: 11 }, boxWidth: 12 },
    },
    tooltip: {
      backgroundColor: "rgba(15,23,42,0.95)",
      titleColor: "#e2e8f0",
      bodyColor: "#94a3b8",
      borderColor: "rgba(99,179,237,0.3)",
      borderWidth: 1,
    },
  },
};

function ChartCard({ title, icon, children, height = 260, extra }) {
  return (
    <div className="card h-100">
      <div className="card-header d-flex align-items-center justify-content-between">
        <div className="d-flex align-items-center gap-2">
          <i className={`bi ${icon} text-primary`} />
          <span className="fw-semibold">{title}</span>
        </div>
        {extra}
      </div>
      <div className="card-body" style={{ height, position: "relative" }}>
        {children}
      </div>
    </div>
  );
}

export default function Analytics({ refreshKey }) {
  const [runs, setRuns] = useState([]);
  const [recoverySummary, setRecoverySummary] = useState(null);
  const [failureLogs, setFailureLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
  const [
    runsResponse,
    summaryResponse,
    failuresResponse
  ] = await Promise.all([
    fetchPipelineRuns({ limit: 30 }),
    fetchRecoverySummary(),
    fetchFailureLogs({ limit: 200 }),
  ]);

  // Pipeline runs must be an array.
  if (!Array.isArray(runsResponse.data)) {
    throw new Error("Invalid pipeline runs response from API.");
  }

  // Failure logs must be an array.
  if (!Array.isArray(failuresResponse.data)) {
    throw new Error("Invalid failure logs response from API.");
  }

  setRuns([...runsResponse.data].reverse());
  setRecoverySummary(summaryResponse.data || {});
  setFailureLogs(failuresResponse.data);

} catch (e) {
  setError(e.message);
} finally {
  setLoading(false);
}
  }, []);

  useEffect(() => { load(); }, [load, refreshKey]);

  // Derived KPIs
  const totalRuns = runs.length;
  const totalLoaded = runs.reduce((s, r) => s + (r.records_loaded || 0), 0);
  const successRuns = runs.filter(r => r.status === "SUCCESS").length;
  const successRate = totalRuns ? Math.round((successRuns / totalRuns) * 100) : 0;
  const avgDuration = totalRuns
    ? runs.reduce((s, r) => s + (r.duration_seconds || 0), 0) / totalRuns
    : 0;

  // Chart 1: Records over time (line)
  const labels = runs.map(r => {
    const d = r.started_at ? new Date(r.started_at) : null;
    return d ? `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}` : `Run #${r.id}`;
  });

  const lineData = {
    labels,
    datasets: [
      {
        label: "Records Loaded",
        data: runs.map(r => r.records_loaded || 0),
        borderColor: CHART_COLORS.primary,
        backgroundColor: CHART_COLORS.primaryFill,
        fill: true,
        tension: 0.4,
        pointRadius: 4,
        pointHoverRadius: 6,
      },
      {
        label: "Records Extracted",
        data: runs.map(r => r.records_extracted || 0),
        borderColor: CHART_COLORS.success,
        backgroundColor: CHART_COLORS.successFill,
        fill: false,
        tension: 0.4,
        pointRadius: 3,
        borderDash: [4, 4],
      },
    ],
  };

  // Chart 2: Loaded vs Failed per run (bar)
  const barData = {
    labels,
    datasets: [
      {
        label: "Loaded",
        data: runs.map(r => r.records_loaded || 0),
        backgroundColor: CHART_COLORS.success,
        borderRadius: 4,
      },
      {
        label: "Failed",
        data: runs.map(r => r.records_failed || 0),
        backgroundColor: CHART_COLORS.danger,
        borderRadius: 4,
      },
      {
        label: "Duplicates",
        data: runs.map(r => r.duplicates_removed || 0),
        backgroundColor: CHART_COLORS.warning,
        borderRadius: 4,
      },
    ],
  };

  // Chart 3: Recovery status doughnut
  const recoveryDoughnutData = (() => {
    const s = recoverySummary || {};
    const recovered = s.recovered || 0;
    const retrying = s.retrying || 0;
    const exhausted = s.exhausted || 0;
    const unresolved = s.unresolved || 0;
    if (!recovered && !retrying && !exhausted && !unresolved) return null;
    return {
      labels: ["Recovered", "Retrying", "Exhausted", "Unresolved"],
      datasets: [{
        data: [recovered, retrying, exhausted, unresolved],
        backgroundColor: [
          CHART_COLORS.success,
          CHART_COLORS.primary,
          CHART_COLORS.danger,
          CHART_COLORS.warning,
        ],
        borderColor: "rgba(15,23,42,0.8)",
        borderWidth: 2,
        hoverOffset: 6,
      }],
    };
  })();

  // Chart 4: Failure types doughnut
  const failureTypeDoughnutData = (() => {
    if (!failureLogs.length) return null;
    const counts = {};
    failureLogs.forEach(f => {
      const t = f.failure_type || "UNKNOWN";
      counts[t] = (counts[t] || 0) + 1;
    });
    const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    const palette = [
      CHART_COLORS.danger, CHART_COLORS.warning, CHART_COLORS.primary,
      CHART_COLORS.info, CHART_COLORS.success, "rgba(249,115,22,1)", "rgba(236,72,153,1)",
    ];
    return {
      labels: entries.map(([t]) => t.replace(/_/g, " ")),
      datasets: [{
        data: entries.map(([, v]) => v),
        backgroundColor: entries.map((_, i) => palette[i % palette.length]),
        borderColor: "rgba(15,23,42,0.8)",
        borderWidth: 2,
        hoverOffset: 6,
      }],
    };
  })();

  // Run status breakdown table
  const statusBreakdown = (() => {
    const counts = { SUCCESS: 0, FAILED: 0, PARTIAL_SUCCESS: 0, RUNNING: 0 };
    runs.forEach(r => { if (counts[r.status] !== undefined) counts[r.status]++; });
    return counts;
  })();

  if (loading) return <div className="page-content"><LoadingSpinner message="Loading analytics data..." /></div>;

  return (
    <div className="page-content">
      {error && (
        <div className="alert alert-danger d-flex align-items-center gap-2 mb-4">
          <i className="bi bi-exclamation-triangle-fill" />
          {error}
          <button className="btn btn-sm btn-outline-danger ms-auto" onClick={load}>Retry</button>
        </div>
      )}

      {/* KPI Row */}
      <div className="stats-grid mb-4">
        <StatCard label="Total Runs" value={fmtNumber(totalRuns)} icon="bi-play-circle" color="primary" />
        <StatCard label="Total Records Loaded" value={fmtNumber(totalLoaded)} icon="bi-database-check" color="success" />
        <StatCard label="Avg Duration" value={fmtDuration(avgDuration)} icon="bi-stopwatch" color="info" />
        <StatCard label="Success Rate" value={`${successRate}%`} icon="bi-graph-up-arrow" color={successRate >= 80 ? "success" : successRate >= 50 ? "warning" : "danger"} />
      </div>

      {/* Charts Row 1 */}
      <div className="row g-4 mb-4">
        <div className="col-12">
          <ChartCard title="Records Processed Over Time" icon="bi-graph-up" height={280}
            extra={<span className="badge bg-primary">{totalRuns} runs</span>}>
            {runs.length === 0 ? (
              <EmptyState icon="bi-graph-up" message="No pipeline runs yet" sub="Run the pipeline to see trend charts" />
            ) : (
              <Line data={lineData} options={baseChartOptions} />
            )}
          </ChartCard>
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="row g-4 mb-4">
        <div className="col-lg-8">
          <ChartCard title="Loaded vs Failed vs Duplicates per Run" icon="bi-bar-chart" height={260}>
            {runs.length === 0 ? (
              <EmptyState icon="bi-bar-chart" message="No pipeline runs yet" sub="Run the pipeline to see bar charts" />
            ) : (
              <Bar data={barData} options={{ ...baseChartOptions, plugins: { ...baseChartOptions.plugins, legend: { ...baseChartOptions.plugins.legend } } }} />
            )}
          </ChartCard>
        </div>
        <div className="col-lg-4">
          <ChartCard title="Run Status Breakdown" icon="bi-pie-chart" height={260}>
            {runs.length === 0 ? (
              <EmptyState icon="bi-pie-chart" message="No runs yet" />
            ) : (
              <>
                <Doughnut
                  data={{
                    labels: ["Success", "Failed", "Partial", "Running"],
                    datasets: [{
                      data: [statusBreakdown.SUCCESS, statusBreakdown.FAILED, statusBreakdown.PARTIAL_SUCCESS, statusBreakdown.RUNNING],
                      backgroundColor: [CHART_COLORS.success, CHART_COLORS.danger, CHART_COLORS.warning, CHART_COLORS.primary],
                      borderColor: "rgba(15,23,42,0.8)",
                      borderWidth: 2,
                      hoverOffset: 6,
                    }],
                  }}
                  options={doughnutOptions}
                />
              </>
            )}
          </ChartCard>
        </div>
      </div>

      {/* Charts Row 3 */}
      <div className="row g-4 mb-4">
        <div className="col-lg-6">
          <ChartCard title="Recovery Status Breakdown" icon="bi-shield-check" height={260}>
            {!recoveryDoughnutData ? (
              <EmptyState icon="bi-shield-check" message="No recovery data yet" sub="Simulate failures to populate recovery stats" />
            ) : (
              <Doughnut data={recoveryDoughnutData} options={doughnutOptions} />
            )}
          </ChartCard>
        </div>
        <div className="col-lg-6">
          <ChartCard title="Failure Type Distribution" icon="bi-exclamation-octagon" height={260}>
            {!failureTypeDoughnutData ? (
              <EmptyState icon="bi-exclamation-octagon" message="No failure data yet" sub="Simulate failures to see distribution" />
            ) : (
              <Doughnut data={failureTypeDoughnutData} options={doughnutOptions} />
            )}
          </ChartCard>
        </div>
      </div>

      {/* Summary Table */}
      <div className="card">
        <div className="card-header d-flex align-items-center gap-2">
          <i className="bi bi-table text-primary" />
          <span className="fw-semibold">Recent Pipeline Run Summary</span>
        </div>
        <div className="card-body p-0">
          {runs.length === 0 ? (
            <EmptyState icon="bi-table" message="No runs yet" />
          ) : (
            <div className="table-responsive">
              <table className="table table-hover mb-0">
                <thead>
                  <tr>
                    <th>Run #</th>
                    <th>Mode</th>
                    <th>Status</th>
                    <th>Extracted</th>
                    <th>Loaded</th>
                    <th>Failed</th>
                    <th>Dupes</th>
                    <th>Duration</th>
                    <th>Started</th>
                  </tr>
                </thead>
                <tbody>
                  {[...runs].reverse().slice(0, 15).map(run => (
                    <tr key={run.id}>
                      <td><code className="text-primary">#{run.id}</code></td>
                      <td><span className={`badge bg-${run.mode === "INCREMENTAL" ? "info" : "secondary"}`}>{run.mode}</span></td>
                      <td>
                        <span className={`badge bg-${run.status === "SUCCESS" ? "success" : run.status === "FAILED" ? "danger" : run.status === "PARTIAL_SUCCESS" ? "warning" : "primary"}`}>
                          {run.status}
                        </span>
                      </td>
                      <td>{fmtNumber(run.records_extracted)}</td>
                      <td className="text-success">{fmtNumber(run.records_loaded)}</td>
                      <td className={run.records_failed > 0 ? "text-danger" : ""}>{fmtNumber(run.records_failed)}</td>
                      <td className="text-warning">{fmtNumber(run.duplicates_removed)}</td>
                      <td className="text-muted small">{fmtDuration(run.duration_seconds)}</td>
                      <td className="text-muted small">{fmtDate(run.started_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
