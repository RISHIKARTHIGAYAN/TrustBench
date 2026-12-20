# TrustBench Dashboard

TrustBench is a Document AI Reliability & Evaluation Platform for benchmarking OCR engines across controlled image degradations and field-level extraction accuracy.

## Architecture

- **Frontend (`trustbench-dashboard`)**: React 19 + TypeScript + Vite single-page application using `axios` for REST API communication.
- **Backend (`trustbench/backend/app`)**: FastAPI service with SQLite persistence for datasets, dataset versions, experiments, and per-sample OCR results.

## Core Workflow

1. **Overview**: High-level summary of saved experiments, aggregate CER/WER, field accuracy, and latency.
2. **Datasets**: Manage versioned document datasets, inspect provenance metadata and content hashes, upload JSON sample arrays, and export dataset versions.
3. **Run Benchmark**: Configure evaluation source (synthetic KYC document generation or a registered dataset version), select an available OCR engine, set deterministic seed and sample count, and choose degradation scenarios.
4. **Scenario Analysis**: Compare OCR reliability under controlled degradations (brightness, contrast, Gaussian blur, low resolution, JPEG compression, combined degradation) against the unmodified baseline using a color-coded **Scenario Reliability Heatmap** and comparison bar charts.
5. **Field Analysis**: Inspect per-field extraction accuracy and failure classifications (`exact`, `normalized`, `partial`, `missing`, `incorrect`) via a **Field Failure Breakdown** stacked bar chart and classification table.
6. **Experiment History**: Search, filter, view a chronological **OCR Performance Trend** (CER or Field Accuracy), and compare persisted experiments with paired/unpaired delta tables.
7. **Experiment Details**: Inspect experiment metadata, aggregate metrics, and paginated per-sample OCR outputs with expandable field-level comparisons.

## Evaluation Metrics

- **CER (Character Error Rate)**: Edit distance normalized by ground-truth character length (lower is better).
- **WER (Word Error Rate)**: Word-level edit distance (lower is better).
- **Field Accuracy / Normalized Field Accuracy**: Exact and normalized match rates against ground-truth document fields.
- **Field Coverage**: Proportion of expected fields extracted.
- **Latency**: Per-sample OCR inference time in milliseconds.

## Local Execution

```bash
cd trustbench-dashboard
npm install
npm run dev
```

Set `VITE_API_BASE_URL` (e.g., `http://127.0.0.1:8001` in `.env.local` when port `8000` is occupied by another local service; defaults to `http://127.0.0.1:8000`) to point to the TrustBench FastAPI backend.

## Verification

```bash
npm run lint
npm run build
```

## Limitations

- Synthetic KYC documents are intended for controlled robustness benchmarking and do not constitute production KYC validation.
- Small sample sizes (`< 30` samples) provide directional indicators rather than statistically significant guarantees.
