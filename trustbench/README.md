# TrustBench — KYC OCR Robustness Benchmarking

TrustBench is a reproducible, quantitative evaluation platform for measuring **KYC document OCR robustness** under controlled capture-quality degradations using **synthetic documents only**.

## Architecture

```mermaid
flowchart LR
  UI["React + TypeScript Dashboard (trustbench-dashboard)"] -->|HTTP/JSON| API["FastAPI Backend (trustbench/backend)"]
  API --> Service["Benchmark & Analysis Services"]
  Service --> Synth["Synthetic Document Generator"]
  Service --> Scenario["Scenario Engine (7 Capture Conditions)"]
  Service --> OCR["RapidOCR Adapter + Shared Field Extractor"]
  Service --> Metrics["CER / WER / Field Classification Evaluator"]
  Service --> DB["SQLite ExperimentStore"]
```

## Features

- **7-Scenario Robustness Matrix**: `original` (baseline), `brightness_dark`, `contrast_low`, `gaussian_blur`, `low_resolution`, `jpeg_compressed`, and `combined_degradation`.
- **Shared Structured Field Extraction**: Extracts `full_name`, `reference_number`, `date_of_birth`, `address`, `expiry_date`, and `document_category` without ground-truth leakage.
- **Granular Evaluation Metrics**:
  - **CER / WER**: Character Error Rate and Word Error Rate computed over succeeded OCR cases.
  - **Exact Field Accuracy**: Raw value equality after label stripping (`exact / total_fields`).
  - **Normalized Field Accuracy**: `(exact + normalized) / total_fields` after whitespace normalization (case preserved).
  - **Field Coverage**: `(exact + normalized + partial) / total_fields`.
  - **Failure Rate**: `failure_count / sample_count` (all attempted cases in denominator).
- **Persistent Experiments & Comparison**: SQLite storage with aggregate and per-scenario deltas (`Candidate − Baseline`).
- **6-Section Dashboard**: Overview, Run Benchmark, Scenario Analysis, Field Analysis, Experiment History, and Experiment Details (with pagination and CSV/JSON export).

## Startup Instructions

### Backend (`trustbench/backend`)
```powershell
cd trustbench\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### Frontend (`trustbench-dashboard`)
```powershell
cd trustbench-dashboard
npm install
npm run dev
```
Configure `VITE_API_BASE_URL` in `.env` (defaults to `http://127.0.0.1:8000`).

## API Endpoints (`/api/v1/experiments`)

- `POST /api/v1/experiments/run` — Run a synthetic OCR benchmark and persist results.
- `GET /api/v1/experiments` — List persisted experiments.
- `GET /api/v1/experiments/{experiment_id}` — Get experiment metadata, scenarios, and per-scenario aggregates.
- `GET /api/v1/experiments/{experiment_id}/results` — Get per-sample evaluation records.
- `GET /api/v1/experiments/compare?baseline_id=...&candidate_id=...` — Compare two persisted experiments.

## Example Benchmark Results (`d34b390d-fa8e-4389-b636-985fca11c386`, 10 samples × 7 scenarios = 70 cases)

| Scenario | Succeeded | Failure Rate | Mean CER | Mean WER | Exact Field Acc | Mean Latency |
| --- | --- | --- | --- | --- | --- | --- |
| `original` | 10/10 | 0.0% | 0.2098 | 0.905 | 73.3% | 1759.5 ms |
| `brightness_dark` | 10/10 | 0.0% | 0.1705 | 0.475 | 93.3% | 1709.4 ms |
| `contrast_low` | 10/10 | 0.0% | 0.1960 | 0.750 | 81.7% | 1615.5 ms |
| `low_resolution` | 10/10 | 0.0% | 0.1559 | 0.340 | 100.0% | 1578.2 ms |
| `jpeg_compressed` | 10/10 | 0.0% | 0.2180 | 0.985 | 68.3% | 1404.0 ms |
| `combined_degradation` | 10/10 | 0.0% | 0.1910 | 0.855 | 81.7% | 1473.3 ms |

## Reproducible Demo Workflow

1. Start the backend and frontend servers.
2. Open **Run Benchmark**, select `rapidocr`, `sample_count = 2`, `seed = 42`, and all 7 scenarios.
3. Click **Run Benchmark**; upon completion, inspect per-sample OCR output and field classifications in **Experiment Details**, or export CSV/JSON.
4. Open **Scenario Analysis** and **Field Analysis** to inspect CER/WER degradation and weak fields.
5. Open **Experiment History** to compare any two persisted experiments.

## Synthetic-Data Limitations & Ethical Use

- **Synthetic Only**: All documents are programmatically generated placeholders. Results **do not** validate real-world KYC document authenticity, fraud resistance, or production accuracy on real Aadhaar, PAN, or customer identity documents.
- **No PII**: No real customer data is stored or processed.
