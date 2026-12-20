# TrustBench Benchmark Reporting & Export Guide

## Available Export Formats
1. **PDF Report (`GET /api/v1/experiments/{experiment_id}/report/pdf`)**
   - Deterministic PDF 1.4 document containing cover metadata, executive summary, scenario-level metrics, field-level breakdown, small-sample cautions (`n < 30`), and a synthetic-data disclaimer footer.
2. **CSV Export (`GET /api/v1/experiments/{experiment_id}/report/csv?scope=summary|scenarios|fields|samples`)**
   - UTF-8 CSV with spreadsheet formula-injection sanitization (`=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`).
   - Supports `summary`, `scenarios` (default), `fields`, and `samples` (capped at 1,000 rows).
3. **JSON Export (`GET /api/v1/experiments/{experiment_id}/export/json`)**
   - Versioned schema (`export_schema_version: "1.0.0"`) with experiment metadata, aggregate metrics, per-scenario metrics, and per-sample results (capped at 1,000 samples).

## Security & Limitations
- All reporting endpoints require a valid Bearer JWT and enforce `workspace_id` ownership (cross-tenant requests return `404`).
- Synthetic KYC documents are for controlled robustness benchmarking only and do not constitute production KYC validation.
