# API Reference (`/api/v1/experiments`)

- `GET /health` — Backend health check.
- `POST /api/v1/experiments/run` — Run a synthetic OCR benchmark (`ocr_model`, `sample_count`, `seed`, `scenarios`) and persist results.
- `GET /api/v1/experiments` — List persisted experiments (`ExperimentSummaryResponse[]`).
- `GET /api/v1/experiments/{experiment_id}` — Get experiment metadata, scenarios, and per-scenario aggregates (`ExperimentDetailResponse`).
- `GET /api/v1/experiments/{experiment_id}/results` — Get per-sample evaluation records (`ExperimentResultItemSchema[]`).
- `GET /api/v1/experiments/compare?baseline_id=...&candidate_id=...` — Compare two persisted experiments (`ExperimentCompareResponse`).
