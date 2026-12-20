"""Tests for PDF, CSV, and JSON benchmark reporting and tenant isolation."""

import uuid
from fastapi.testclient import TestClient

from app.services.report_service import build_experiment_csv, build_experiment_json, build_experiment_pdf


def _sample_experiment(exp_id: str = "exp_test_001") -> dict:
    return {
        "experiment_id": exp_id,
        "dataset_id": "synthetic_kyc",
        "dataset_version": "1.0.0",
        "ocr_model": "rapidocr",
        "ocr_version": "1.4.0",
        "software_version": "0.2.0",
        "evaluation_version": "1.0.0",
        "seed": 42,
        "created_at": "2026-12-21T00:00:00+00:00",
        "sample_count": 10,
        "success_count": 10,
        "failure_count": 0,
        "aggregate_metrics": {
            "mean_cer": 0.045,
            "mean_wer": 0.12,
            "mean_field_accuracy": 0.9,
            "mean_normalized_field_accuracy": 0.95,
            "mean_field_coverage": 1.0,
            "failure_rate": 0.0,
            "mean_latency_ms": 42.5,
            "per_field_breakdown": {
                "full_name": {
                    "exact": 9,
                    "normalized": 1,
                    "partial": 0,
                    "missing": 0,
                    "incorrect": 0,
                    "exact_rate": 0.9,
                    "normalized_rate": 1.0,
                }
            },
        },
        "per_scenario_metrics": {
            "original": {
                "sample_count": 10,
                "success_count": 10,
                "failure_rate": 0.0,
                "mean_cer": 0.045,
                "mean_wer": 0.12,
                "mean_field_accuracy": 0.9,
                "mean_normalized_field_accuracy": 0.95,
                "mean_field_coverage": 1.0,
                "mean_latency_ms": 42.5,
            }
        },
    }


def test_pdf_csv_json_builders() -> None:
    exp = _sample_experiment()
    pdf_bytes = build_experiment_pdf(exp)
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert b"exp_test_001" in pdf_bytes
    assert b"Synthetic benchmark" in pdf_bytes

    # CSV formula injection protection
    exp_formula = _sample_experiment("=CMD('calc')")
    csv_text = build_experiment_csv(exp_formula, [], scope="summary")
    assert "'=CMD('calc')" in csv_text

    json_payload = build_experiment_json(exp, [])
    assert json_payload["export_schema_version"] == "1.0.0"
    assert json_payload["experiment"]["experiment_id"] == "exp_test_001"


def test_report_endpoints_require_auth_and_enforce_isolation(client: TestClient) -> None:
    assert client.get("/api/v1/experiments/nonexistent/report/pdf").status_code == 401
    assert client.get("/api/v1/experiments/nonexistent/report/csv").status_code == 401
    assert client.get("/api/v1/experiments/nonexistent/export/json").status_code == 401

    tag = uuid.uuid4().hex[:6]
    token = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Reporter", "email": f"rep_{tag}@example.com", "password": "ReportPass1"},
    ).json()["access_token"]

    assert client.get("/api/v1/experiments/nonexistent/report/pdf", headers={"Authorization": f"Bearer {token}"}).status_code == 404
