"""Unit and persistence tests for Milestone 4 quantitative OCR robustness benchmarking."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from app.core.db import ExperimentStore
from app.engines.benchmark_runner import (
    DEFAULT_BENCHMARK_SCENARIOS,
    _aggregate_rows,
    compare_experiments,
    run_benchmark_experiment,
)
from app.engines.ocr.base import OCRAdapter, OCRResult
from app.schemas.experiments import (
    ExperimentCompareResponse,
    ExperimentDetailResponse,
    ExperimentResultItemSchema,
)


class _MockOCRAdapter(OCRAdapter):
    """Deterministic mock OCR adapter that never sees ground truth."""

    def __init__(self, *, fail_every_n: int = 0, version: str = "1.0-mock") -> None:
        self._fail_every_n = fail_every_n
        self._version = version
        self.calls = 0

    @property
    def model_name(self) -> str:
        return "mock_ocr"

    @property
    def model_version(self) -> str:
        return self._version

    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        self.calls += 1
        if self._fail_every_n and self.calls % self._fail_every_n == 0:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                latency_ms=5.0,
                success=False,
                error="Simulated OCR engine failure",
                mean_confidence=None,
            )
        mean_luma = float(np.mean(image_bgr))
        if mean_luma < 80:
            text = "Name:Maya  Sharma \nRefNo:SYN-877572-45\nDOB:1982-04"
        else:
            text = (
                "Name:MayaSharma\n"
                "RefNo:SYN-877572-45\n"
                "DOB:1982-04-05\n"
                "Address:114SampleStreet,Jaipur\n"
                "Expiry: 2029-10-14\n"
                "Category:SYNTH_ID_CARD"
            )
        return OCRResult(
            model_name=self.model_name,
            model_version=self.model_version,
            full_text=text,
            latency_ms=10.0 + (self.calls % 3),
            success=True,
            mean_confidence=None,
        )


def test_seven_scenarios_evaluated_deterministically() -> None:
    expected_types = {
        "original",
        "brightness",
        "contrast",
        "gaussian_blur",
        "resolution_reduction",
        "jpeg_compression",
        "combined_degradation",
    }
    assert {s["scenario_type"] for s in DEFAULT_BENCHMARK_SCENARIOS} == expected_types

    adapter1 = _MockOCRAdapter()
    adapter2 = _MockOCRAdapter()
    exp1, res1 = run_benchmark_experiment(adapter1, sample_count=2, seed=42)
    exp2, res2 = run_benchmark_experiment(adapter2, sample_count=2, seed=42)

    assert len(exp1["per_scenario_metrics"]) == 7
    assert exp1["sample_count"] == 14
    assert len(res1) == 14
    assert exp1["per_scenario_metrics"] == exp2["per_scenario_metrics"]
    assert [r["scenario_params"] for r in res1] == [r["scenario_params"] for r in res2]


def test_failure_handling_and_aggregate_denominators() -> None:
    adapter = _MockOCRAdapter(fail_every_n=2)
    exp, results = run_benchmark_experiment(adapter, sample_count=2, seed=7)

    assert exp["sample_count"] == 14
    assert exp["success_count"] == 7
    assert exp["failure_count"] == 7
    agg = exp["aggregate_metrics"]
    assert agg["failure_rate"] == 0.5
    assert agg["success_rate"] == 0.5
    assert agg["median_latency_ms"] is not None

    failed_rows = [r for r in results if not r["success"]]
    assert len(failed_rows) == 7
    assert all(r["error"] == "Simulated OCR engine failure" for r in failed_rows)
    assert all(r["mean_confidence"] is None for r in results)

    empty_agg = _aggregate_rows([])
    assert empty_agg["sample_count"] == 0
    assert empty_agg["failure_rate"] == 0.0
    assert empty_agg["mean_cer"] is None


def test_persistence_across_connections_and_comparison(tmp_path: Path) -> None:
    db_path = tmp_path / "bench.db"
    store_writer = ExperimentStore(db_path)

    exp_a, res_a = run_benchmark_experiment(_MockOCRAdapter(version="1.0"), sample_count=2, seed=42)
    exp_b, res_b = run_benchmark_experiment(_MockOCRAdapter(fail_every_n=3, version="2.0"), sample_count=2, seed=42)
    store_writer.save_experiment(exp_a, res_a)
    store_writer.save_experiment(exp_b, res_b)

    # Separate connection simulates process restart
    store_reader = ExperimentStore(db_path)
    loaded_a = store_reader.get_experiment(exp_a["experiment_id"])
    loaded_b = store_reader.get_experiment(exp_b["experiment_id"])
    loaded_res_a = store_reader.get_experiment_results(exp_a["experiment_id"])

    assert loaded_a is not None and loaded_b is not None
    assert len(loaded_res_a) == 14

    ExperimentDetailResponse(**loaded_a)
    for row in loaded_res_a:
        ExperimentResultItemSchema(**row)

    cmp_out = compare_experiments(loaded_a, loaded_b)
    cmp_schema = ExperimentCompareResponse(**cmp_out)
    assert "original" in cmp_schema.per_scenario_deltas
    assert cmp_schema.aggregate_deltas["failure_rate_delta"] is not None
