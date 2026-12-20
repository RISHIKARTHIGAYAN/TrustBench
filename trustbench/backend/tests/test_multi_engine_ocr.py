"""Tests for multi-engine OCR registry, adapters, API endpoints, and cross-engine pairing."""

import numpy as np
from fastapi.testclient import TestClient
import pytest

from app.engines.benchmark_runner import compare_experiments
from app.engines.ocr import get_ocr_registry
from app.engines.ocr.adapters.paddleocr_adapter import PaddleOCRAdapter
from app.engines.ocr.adapters.tesseract_adapter import TesseractOCRAdapter
from app.main import app


def test_registry_lists_all_three_engines() -> None:
    registry = get_ocr_registry()
    engines = {e["engine_id"]: e for e in registry.list_engines()}
    assert {"rapidocr", "tesseract", "paddleocr"} <= set(engines.keys())
    assert engines["rapidocr"]["available"] is True
    assert engines["rapidocr"]["version"] is not None


def test_registry_rejects_unavailable_or_unknown_engine_without_fallback() -> None:
    registry = get_ocr_registry()
    with pytest.raises(ValueError, match="Unsupported OCR engine"):
        registry.create_adapter("nonexistent_engine")

    engines = {e["engine_id"]: e for e in registry.list_engines()}
    if not engines["tesseract"]["available"]:
        with pytest.raises(ValueError, match="unavailable"):
            registry.create_adapter("tesseract")


def test_ocr_engines_api_endpoints() -> None:
    client = TestClient(app)
    resp = client.get("/api/v1/ocr/engines")
    assert resp.status_code == 200
    ids = {e["engine_id"] for e in resp.json()}
    assert {"rapidocr", "tesseract", "paddleocr"} <= ids

    detail = client.get("/api/v1/ocr/engines/rapidocr")
    assert detail.status_code == 200
    assert detail.json()["engine_id"] == "rapidocr"

    missing = client.get("/api/v1/ocr/engines/unknown")
    assert missing.status_code == 404


def test_optional_adapters_fail_gracefully_when_unavailable() -> None:
    img = np.full((100, 200, 3), 255, dtype=np.uint8)
    if not TesseractOCRAdapter.is_available():
        tess = TesseractOCRAdapter()
        res = tess.extract_text(img)
        assert res.success is False
        assert res.error is not None

    if not PaddleOCRAdapter.is_available():
        paddle = PaddleOCRAdapter()
        res = paddle.extract_text(img)
        assert res.success is False
        assert res.error is not None


def test_cross_engine_paired_comparison() -> None:
    base = {
        "experiment_id": "exp-rapid",
        "dataset_id": "synthetic_kyc_v1",
        "dataset_version": "1.0.0",
        "seed": 42,
        "normalization_config": {"unicode_form": "NFKC"},
        "ocr_model": "rapidocr",
        "ocr_version": "1.4.4",
        "aggregate_metrics": {"mean_cer": 0.15, "per_field_breakdown": {}},
        "per_scenario_metrics": {},
    }
    cand = {
        **base,
        "experiment_id": "exp-tess",
        "ocr_model": "tesseract",
        "ocr_version": "5.3.0",
        "aggregate_metrics": {"mean_cer": 0.25, "per_field_breakdown": {}},
    }
    rows_b = [
        {"sample_id": f"s{i}", "scenario_name": "original", "success": True, "cer": 0.15, "wer": 0.2, "field_accuracy": 0.9, "normalized_field_accuracy": 0.95}
        for i in range(5)
    ]
    rows_c = [
        {"sample_id": f"s{i}", "scenario_name": "original", "success": True, "cer": 0.25, "wer": 0.3, "field_accuracy": 0.8, "normalized_field_accuracy": 0.85}
        for i in range(5)
    ]
    comp = compare_experiments(base, cand, baseline_results=rows_b, candidate_results=rows_c)
    assert comp["is_paired"] is True
    assert comp["paired_sample_count"] == 5
    assert comp["baseline_model"] == "rapidocr@1.4.4"
    assert comp["candidate_model"] == "tesseract@5.3.0"


def test_tesseract_line_reconstruction_preserves_labels_and_handles_missing_conf() -> None:
    from app.engines.ocr.adapters.tesseract_adapter import _reconstruct_lines_from_tesseract_data
    from app.engines.ocr_extraction import extract_all_fields

    data = {
        "text": ["", "Full", "Name:", "Aarav", "Sharma", "DOB:", "1990-01-15", "   "],
        "conf": [-1, 95, 92, 90, 88, -1, 94, -1],
        "left": [0, 10, 50, 110, 160, 10, 60, 0],
        "top": [0, 10, 10, 10, 10, 40, 40, 0],
        "width": [0, 30, 50, 45, 60, 40, 90, 0],
        "height": [0, 20, 20, 20, 20, 20, 20, 0],
        "block_num": [1, 1, 1, 1, 1, 2, 2, 2],
        "par_num": [1, 1, 1, 1, 1, 1, 1, 1],
        "line_num": [1, 1, 1, 1, 1, 1, 1, 2],
        "word_num": [0, 1, 2, 3, 4, 1, 2, 1],
    }
    blocks, full_text, mean_conf = _reconstruct_lines_from_tesseract_data(data)
    assert len(blocks) == 6
    assert full_text == "Full Name: Aarav Sharma\nDOB: 1990-01-15"
    assert mean_conf == round((0.95 + 0.92 + 0.90 + 0.88 + 0.94) / 5, 4)

    fields = extract_all_fields(full_text)
    assert fields["full_name"] == "Aarav Sharma"
    assert fields["date_of_birth"] == "1990-01-15"
