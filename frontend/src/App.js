import React, { useState, useEffect, useCallback } from "react";
import { BrowserRouter, Routes, Route, useLocation } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Header from "./components/Header";
import { fetchHealth } from "./api/client";

import Dashboard from "./pages/Dashboard";
import DataSources from "./pages/DataSources";
import IncrementalProcessing from "./pages/IncrementalProcessing";
import DataTransformation from "./pages/DataTransformation";
import FailureDetection from "./pages/FailureDetection";
import AutomatedRecovery from "./pages/AutomatedRecovery";
import FailureSimulation from "./pages/FailureSimulation";
import Logs from "./pages/Logs";
import Analytics from "./pages/Analytics";

const PAGE_META = {
  "/": { title: "Dashboard", subtitle: "Pipeline health and system overview" },
  "/analytics": { title: "Analytics", subtitle: "Charts and performance metrics" },
  "/data-sources": { title: "Data Sources", subtitle: "Upload and manage CSV datasets" },
  "/incremental-processing": { title: "Incremental Processing", subtitle: "Run ETL pipeline with watermark tracking" },
  "/data-transformation": { title: "Data Transformation", subtitle: "Target records and dead-letter queue" },
  "/failure-detection": { title: "Failure Detection", subtitle: "Classified errors and failure logs" },
  "/automated-recovery": { title: "Automated Recovery", subtitle: "Recovery engine and checkpoint status" },
  "/failure-simulation": { title: "Failure Simulation", subtitle: "Simulate errors to test self-healing" },
  "/logs": { title: "Execution Logs", subtitle: "Complete pipeline run history" },
};

function AppInner() {
  const location = useLocation();
  const [dbConnected, setDbConnected] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const meta = PAGE_META[location.pathname] || { title: "PulseETL", subtitle: "" };

  const checkHealth = useCallback(async () => {
    try {
      const h = await fetchHealth();
      setDbConnected(h?.data?.database?.connected ?? false);
    } catch (error) {
      console.error("Health check failed:", error);
      setDbConnected(false);
    }
  }, []);

  // Poll health every 30 seconds
  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  const handleRefresh = useCallback(() => {
    setRefreshKey(k => k + 1);
    checkHealth();
  }, [checkHealth]);

  return (
    <div className="app-wrapper">
      <Sidebar dbConnected={dbConnected} />
      <div className="main-content">
        <Header
          title={meta.title}
          subtitle={meta.subtitle}
          dbConnected={dbConnected}
          onRefresh={handleRefresh}
        />
        <div className="content-area">
          <Routes>
            <Route path="/" element={<Dashboard refreshKey={refreshKey} />} />
            <Route path="/analytics" element={<Analytics refreshKey={refreshKey} />} />
            <Route path="/data-sources" element={<DataSources refreshKey={refreshKey} />} />
            <Route path="/incremental-processing" element={<IncrementalProcessing refreshKey={refreshKey} />} />
            <Route path="/data-transformation" element={<DataTransformation refreshKey={refreshKey} />} />
            <Route path="/failure-detection" element={<FailureDetection refreshKey={refreshKey} />} />
            <Route path="/automated-recovery" element={<AutomatedRecovery refreshKey={refreshKey} />} />
            <Route path="/failure-simulation" element={<FailureSimulation refreshKey={refreshKey} />} />
            <Route path="/logs" element={<Logs refreshKey={refreshKey} />} />
          </Routes>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppInner />
    </BrowserRouter>
  );
}
