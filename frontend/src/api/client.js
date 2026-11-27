import axios from "axios";

export const apiClient = axios.create({
  baseURL: process.env.REACT_APP_API_BASE_URL || "",
  timeout: 30000,
  headers: { "Content-Type": "application/json" },
});

// ── Health ──────────────────────────────────────────────────────────
export const fetchHealth = () => apiClient.get("/api/health");

// ── Data Sources ────────────────────────────────────────────────────
export const fetchSamples       = () => apiClient.get("/api/sources/samples");
export const loadSample         = (filename) => apiClient.post(`/api/sources/load-sample/${encodeURIComponent(filename)}`);
export const uploadCsv          = (formData) => apiClient.post("/api/sources/upload", formData, { headers: { "Content-Type": "multipart/form-data" } });
export const fetchDatasets      = () => apiClient.get("/api/sources/datasets");
export const fetchPreview       = (params) => apiClient.get("/api/sources/preview", { params });
export const deleteDataset      = (sourceFile) => apiClient.delete(`/api/sources/datasets/${encodeURIComponent(sourceFile)}`);

// ── Database ────────────────────────────────────────────────────────
export const fetchDbStatus      = () => apiClient.get("/api/db/status");
export const initDatabase       = () => apiClient.post("/api/db/init");
export const fetchTable         = (tableName, params) => apiClient.get(`/api/db/tables/${tableName}`, { params });
export const fetchTargetData    = (params) => apiClient.get("/api/db/target-data", { params });
export const fetchDeadLetter    = (params) => apiClient.get("/api/db/dead-letter", { params });

// ── Pipeline ────────────────────────────────────────────────────────
export const triggerPipeline    = (payload) => apiClient.post("/api/pipeline/run", payload);
export const fetchPipelineRuns  = (params) => apiClient.get("/api/pipeline/runs", { params });
export const fetchCheckpoint    = () => apiClient.get("/api/pipeline/checkpoint");
export const resetCheckpoint    = (payload) => apiClient.post("/api/pipeline/checkpoint/reset", payload);

// ── Recovery & Simulation ───────────────────────────────────────────
export const simulateFailure    = (payload) => apiClient.post("/api/recovery/simulate", payload);
export const fetchFailureLogs   = (params) => apiClient.get("/api/recovery/failures", { params });
export const fetchFailureLog    = (id) => apiClient.get(`/api/recovery/failures/${id}`);
export const fetchRecoveryHistory = (params) => apiClient.get("/api/recovery/history", { params });
export const fetchRecoverySummary = () => apiClient.get("/api/recovery/summary");
export const fetchCheckpointState = (runId) => apiClient.get("/api/recovery/checkpoint-state", { params: { run_id: runId } });
