# Experiment Reproducibility

Every benchmark run executed via `run_benchmark_experiment` or `POST /api/v1/experiments/run` records:
- `experiment_id` (UUID)
- `dataset_id` and `dataset_version`
- `ocr_model` and `ocr_version`
- `software_version`
- `seed` and `created_at` (UTC ISO-8601)
- `sample_count`, `success_count`, `failure_count`
- `aggregate_metrics` and `per_scenario_metrics` (including degradation deltas relative to `original`)

Metadata and sample-level results are persisted in SQLite (`DATABASE_PATH`, default `trustbench_experiments.db`).
Compare any two experiments using `GET /api/v1/experiments/compare?baseline_id=...&candidate_id=...`.
