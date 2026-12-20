"""Integration and unit tests for OCR adapter, batch runner, persistence, and API."""

from pathlib import Path
import os
import tempfile
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.db import ExperimentStore
from app.engines.benchmark_runner import compare_experiments, run_benchmark_experiment
from app.engines.ocr import get_ocr_adapter
from app.engines.ocr.base import OCRAdapter, OCRResult
from app.engines.synthetic_docs import generate_synthetic_document
from app.main import app
from tests.conftest import encode_bgr_to_png_bytes


class _PartiallyFailingAdapter(OCRAdapter):
    """Test adapter that fails on the second call to verify batch failure isolation."""

    def __init__(self) -> None:
        self._calls = 0

    @property
    def model_name(self) -> str:
        return "test_partial_fail"

    @property
    def model_version(self) -> str:
        return "0.0.1"

    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        self._calls += 1
        if self._calls == 2:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                success=False,
                error="Simulated sample failure",
            )
        return OCRResult(
            model_name=self.model_name,
            model_version=self.model_version,
            full_text="SYNTHETIC TEST DOCUMENT",
            latency_ms=1.0,
            success=True,
        )


def test_batch_runner_records_individual_failures_without_aborting() -> None:
    adapter = _PartiallyFailingAdapter()
    exp, results = run_benchmark_experiment(
        adapter,
        sample_count=2,
        seed=42,
        scenarios=[{"name": "original", "scenario_type": "original", "params": {}}],
    )
    assert exp["sample_count"] == 2
    assert exp["success_count"] == 1
    assert exp["failure_count"] == 1
    assert results[1]["success"] is False
    assert "Simulated sample failure" in results[1]["error"]


def test_experiment_persistence_and_comparison(tmp_path: Path) -> None:
    store = ExperimentStore(tmp_path / "test_exp.db")
    adapter = _PartiallyFailingAdapter()
    exp1, res1 = run_benchmark_experiment(
        adapter,
        sample_count=2,
        seed=42,
        scenarios=[{"name": "original", "scenario_type": "original", "params": {}}],
    )
    exp2, res2 = run_benchmark_experiment(
        adapter,
        sample_count=2,
        seed=42,
        scenarios=[{"name": "original", "scenario_type": "original", "params": {}}],
    )
    store.save_experiment(exp1, res1)
    store.save_experiment(exp2, res2)

    listed = store.list_experiments()
    assert len(listed) == 2
    fetched = store.get_experiment(exp1["experiment_id"])
    assert fetched is not None
    assert fetched["experiment_id"] == exp1["experiment_id"]

    comp = compare_experiments(exp1, exp2)
    assert comp["baseline_id"] == exp1["experiment_id"]
    assert comp["candidate_id"] == exp2["experiment_id"]


def test_persistence_across_database_connections(tmp_path: Path) -> None:
    """Test that experiments survive backend restarts / database connection changes.
    
    Verifies that experiments persisted to SQLite can be read back after
    creating a new ExperimentStore connection with the same database path.
    """
    from app.core.db import ExperimentStore
    from app.engines.benchmark_runner import run_benchmark_experiment
    from app.engines.ocr import get_ocr_adapter
    from app.engines.synthetic_docs import generate_synthetic_document
    
    db_path = str(tmp_path / "persistence_test.db")
    
    # First connection: run and persist experiment
    adapter = get_ocr_adapter("rapidocr")
    sample = generate_synthetic_document(0, seed=42)
    exp, results = run_benchmark_experiment(
        adapter, sample_count=1, seed=42,
    )
    store = ExperimentStore(db_path)
    store.save_experiment(exp, results)
    
    # Verify experiment is stored
    loaded = store.get_experiment(exp["experiment_id"])
    assert loaded is not None, "Experiment should be persisted in SQLite"
    assert loaded["sample_count"] == exp["sample_count"]
    assert loaded["failure_count"] == exp["failure_count"]
    
    # Get results
    results_store = store.get_experiment_results(exp["experiment_id"])
    assert len(results_store) == 7  # 1 sample x 7 scenarios (original + 6 degradations)
    
    # Second connection with same DB: verify persistence
    store2 = ExperimentStore(db_path)
    loaded2 = store2.get_experiment(exp["experiment_id"])
    assert loaded2 is not None, "Experiment should survive new database connection"
    assert loaded2["experiment_id"] == loaded["experiment_id"]
    assert loaded2["sample_count"] == loaded["sample_count"]
    
    # Verify results are accessible from second connection
    results_store2 = store2.get_experiment_results(exp["experiment_id"])
    assert len(results_store2) == len(results_store)
    
    # Verify listing works
    listed = store2.list_experiments()
    assert len(listed) >= 1
    
    # Cleanup
    # Cleanup
    try:
        os.remove(db_path)
    except PermissionError:
        pass  # File may be locked on Windows during test teardown


@pytest.mark.integration
def test_rapidocr_real_integration_and_api_endpoints(client: TestClient, tmp_path: Path) -> None:
    # 1. Direct genuine RapidOCR integration on synthetic document
    adapter = get_ocr_adapter("rapidocr")
    sample = generate_synthetic_document(0, seed=42)
    ocr_res = adapter.extract_text(sample.image_bgr)
    assert ocr_res.success is True
    assert ocr_res.model_name == "rapidocr"
    assert len(ocr_res.full_text) > 10
    assert sample.fields["reference_number"] in ocr_res.full_text

    # 2. API endpoints with isolated temp SQLite DB
    db_path = str(tmp_path / "api_test.db")
    app.dependency_overrides[get_settings] = lambda: Settings(database_path=db_path)
    try:
        png_bytes = encode_bgr_to_png_bytes(sample.image_bgr)
        ocr_resp = client.post(
            "/api/v1/ocr/analyze",
            files={"file": ("synth.png", png_bytes, "image/png")},
            data={"ocr_model": "rapidocr"},
        )
        assert ocr_resp.status_code == 200
        assert sample.fields["reference_number"] in ocr_resp.json()["full_text"]

        bad_model = client.post(
            "/api/v1/ocr/analyze",
            files={"file": ("synth.png", png_bytes, "image/png")},
            data={"ocr_model": "nonexistent_ocr"},
        )
        assert bad_model.status_code == 422

        import uuid
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "OCR Test",
                "email": f"ocr_{uuid.uuid4().hex[:6]}@example.com",
                "password": "TestPass123",
            },
        )
        assert reg.status_code == 201
        auth_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        run_resp = client.post(
            "/api/v1/experiments/run",
            json={
                "ocr_model": "rapidocr",
                "sample_count": 2,
                "seed": 42,
                "scenarios": [
                    {"name": "original", "scenario_type": "original", "params": {}},
                    {"name": "gaussian_blur", "scenario_type": "gaussian_blur", "params": {"kernel_size": 7, "sigma": 2.0}},
                ],
            },
            headers=auth_headers,
        )
        assert run_resp.status_code == 200
        exp_id = run_resp.json()["experiment_id"]

        list_resp = client.get("/api/v1/experiments", headers=auth_headers)
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 1

        detail_resp = client.get(f"/api/v1/experiments/{exp_id}", headers=auth_headers)
        assert detail_resp.status_code == 200

        results_resp = client.get(f"/api/v1/experiments/{exp_id}/results", headers=auth_headers)
        assert results_resp.status_code == 200
        assert len(results_resp.json()) == 4

        comp_resp = client.get(
            f"/api/v1/experiments/compare?baseline_id={exp_id}&candidate_id={exp_id}",
            headers=auth_headers,
        )
        assert comp_resp.status_code == 200
        assert comp_resp.json()["aggregate_deltas"]["mean_cer_delta"] == 0.0
    finally:
        app.dependency_overrides.clear()
