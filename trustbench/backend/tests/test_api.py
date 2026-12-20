"""Integration tests for FastAPI endpoints."""

import base64

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from tests.conftest import encode_rgb_to_format_bytes


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "TrustBench"


def test_quality_analyze_valid_image(client: TestClient, sharp_png_bytes: bytes) -> None:
    resp = client.post(
        "/api/v1/quality/analyze",
        files={"file": ("sample.png", sharp_png_bytes, "image/png")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["properties"]["width"] == 640
    assert body["properties"]["height"] == 480
    assert body["usability"]["quality_category"] in {"GOOD", "ACCEPTABLE", "POOR"}
    assert "limitations" in body


def test_quality_analyze_rejects_empty_and_corrupt_files(client: TestClient) -> None:
    empty_resp = client.post(
        "/api/v1/quality/analyze",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty_resp.status_code == 400

    corrupt_resp = client.post(
        "/api/v1/quality/analyze",
        files={"file": ("corrupt.png", b"not-an-image-at-all", "image/png")},
    )
    assert corrupt_resp.status_code == 400


def test_quality_analyze_rejects_unsupported_format(client: TestClient) -> None:
    gif_bytes = encode_rgb_to_format_bytes(100, 100, "GIF")
    resp = client.post(
        "/api/v1/quality/analyze",
        files={"file": ("anim.gif", gif_bytes, "image/gif")},
    )
    assert resp.status_code == 415


def test_quality_analyze_rejects_oversized_file_and_dimensions(client: TestClient, sharp_png_bytes: bytes) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_bytes=1024, max_image_width=100)
    try:
        oversized_resp = client.post(
            "/api/v1/quality/analyze",
            files={"file": ("big.png", sharp_png_bytes, "image/png")},
        )
        assert oversized_resp.status_code == 413

        small_png = encode_rgb_to_format_bytes(200, 50, "PNG")
        dim_resp = client.post(
            "/api/v1/quality/analyze",
            files={"file": ("wide.png", small_png, "image/png")},
        )
        assert dim_resp.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_scenario_preview_valid_and_invalid(client: TestClient, sharp_png_bytes: bytes) -> None:
    resp = client.post(
        "/api/v1/scenarios/preview",
        files={"file": ("sample.png", sharp_png_bytes, "image/png")},
        data={
            "scenario_type": "gaussian_blur",
            "params": '{"kernel_size": 5, "sigma": 1.5}',
            "seed": "42",
            "input_id": "doc-001",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["input_id"] == "doc-001"
    assert body["scenario_type"] == "gaussian_blur"
    assert body["output_format"] == "PNG"
    decoded = base64.b64decode(body["image_base64"])
    assert len(decoded) > 0

    bad_resp = client.post(
        "/api/v1/scenarios/preview",
        files={"file": ("sample.png", sharp_png_bytes, "image/png")},
        data={
            "scenario_type": "gaussian_blur",
            "params": '{"kernel_size": 4}',
        },
    )
    assert bad_resp.status_code == 422
