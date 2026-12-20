# TrustBench System Architecture

```mermaid
flowchart LR
  UI["React 19 + TypeScript + Vite (localhost:5173)"] -->|Bearer JWT + X-Workspace-Id + HttpOnly Cookie| API["FastAPI Backend (127.0.0.1:8001)"]
  CLI["Programmatic Client (tb_live_... API Key)"] -->|Bearer API Key| API
  API --> AUTH["Auth & Workspace Isolation (scrypt, HS256 JWT, SHA-256 Keys)"]
  API --> OCR["OCR & Scenario Engine (RapidOCR, Tesseract, Synthetic KYC)"]
  API --> REP["Reporting Service (PDF 1.4, CSV, JSON)"]
  API --> DB[("SQLite (WAL mode, schema v4.0.0)")]
```

## Components
- **Frontend (`trustbench-dashboard`)**: React 19 + TypeScript + Vite 8 SPA with in-memory JWT storage, automatic refresh-token restoration, workspace switching, visual analytics (Scenario Heatmap, Field Failure Stacked Bars, Performance Trend), and PDF/CSV/JSON export controls.
- **Backend (`trustbench/backend/app`)**: FastAPI service with `ExperimentStore` SQLite persistence, `scrypt` password hashing, HS256 JWTs, HttpOnly refresh-token rotation, scoped `tb_live_...` API keys, and deterministic PDF/CSV/JSON reporting.
