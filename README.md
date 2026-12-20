# TrustBench — Document AI Reliability & Evaluation Platform

[![CI](https://github.com/RISHIKARTHIGAYAN/TrustBench/actions/workflows/ci.yml/badge.svg)](https://github.com/RISHIKARTHIGAYAN/TrustBench/actions/workflows/ci.yml)

**TrustBench** is a multi-tenant Document AI Reliability & Evaluation Platform for benchmarking OCR engines under controlled image capture degradations using **synthetic KYC documents only**.

## Key Capabilities
- **7-Scenario Degradation Matrix**: `original`, `brightness_dark`, `contrast_low`, `gaussian_blur`, `low_resolution`, `jpeg_compressed`, `combined_degradation`.
- **OCR Engine Adapters**: RapidOCR (ONNX Runtime) and Tesseract with zero ground-truth leakage.
- **Quantitative Metrics**: CER, WER, exact/normalized field accuracy, field coverage, OCR failure rate, and mean/median latency.
- **Visual Analytics**: Scenario Reliability Heatmap, Field Failure Breakdown stacked bars, and chronological OCR Performance Trend.
- **Multi-Tenant Auth & RBAC**: `scrypt` password hashing, HS256 JWTs, HttpOnly rotating refresh tokens, workspace isolation, and `admin` / `evaluator` / `viewer` roles.
- **Developer Platform**: Versioned datasets, projects, SHA-256 hashed scoped API keys (`tb_live_...`), and workspace usage analytics.
- **Reporting & Exports**: Deterministic PDF 1.4 reports, formula-safe UTF-8 CSVs, and versioned JSON exports.

## Architecture
See [system-architecture.md](docs/architecture/system-architecture.md) for the full Mermaid diagram and component breakdown.

## Documentation
- [System Architecture](docs/architecture/system-architecture.md)
- [RBAC Policy](docs/security/rbac-policy.md) & [Authorization Matrix](docs/security/authorization-matrix.md)
- [Security Audit](docs/security/security-audit.md)
- [API Key Authentication](docs/api/api-key-authentication.md)
- [Benchmark Report Guide](docs/reporting/benchmark-report-guide.md)
- [Backup & Restore](docs/operations/backup-and-restore.md) & [Deployment Guide](docs/deployment/deployment-guide.md)
- [Demo Walkthrough](docs/portfolio/demo-walkthrough.md) & [Demo Script](docs/portfolio/demo-script.md)

## Quick Start (Local Development)
- **Backend (`http://localhost:8001`)**:
  ```powershell
  cd trustbench\backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
  ```
- **Frontend (`http://localhost:5173`)**:
  ```powershell
  cd trustbench-dashboard
  npm install
  npm run dev
  ```
  Configure `trustbench-dashboard/.env.local` with `VITE_API_BASE_URL=http://localhost:8001`.

## Testing & CI
Automated checks run via [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push and pull request to `main`:
- **Backend (`pytest -q`)**: `cd trustbench/backend; .\.venv\Scripts\python.exe -m pytest -q` (**72 passed, 1 skipped**)
- **Frontend (`npm run lint; npm run build`)**: `cd trustbench-dashboard; npm run lint; npm run build` (**0 warnings, 0 errors**)

## Limitations & Disclaimer
- Synthetic KYC documents are for controlled robustness benchmarking only and do **not** constitute production KYC validation.
- Small sample sizes (`n < 30`) provide directional indicators rather than statistically significant guarantees.
