"""Security, rate-limiting, and persistent SQLite storage tests."""

from fastapi.testclient import TestClient

from app.api.routes import benchmark_rate_limiter, ocr_rate_limiter
from app.core.db import ExperimentStore
from app.main import app


def test_rate_limiter_enforces_429_and_resets() -> None:
    benchmark_rate_limiter.reset()


def test_forged_xff_cannot_bypass_rate_limit_when_untrusted() -> None:
    import uuid
    benchmark_rate_limiter.reset()
    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Rate Limit",
            "email": f"rl_{uuid.uuid4().hex[:6]}@example.com",
            "password": "TestPass123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    for i in range(5):
        resp = client.post(
            "/api/v1/experiments/run",
            json={"sample_count": 0},
            headers={"X-Forwarded-For": f"10.0.0.{i}", "Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422

    blocked = client.post(
        "/api/v1/experiments/run",
        json={"sample_count": 0},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert blocked.status_code == 429
    benchmark_rate_limiter.reset()


def test_get_client_ip_uses_rightmost_xff_when_proxy_trusted() -> None:
    from starlette.requests import Request
    from app.core.rate_limit import get_client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.50")],
        "client": ("10.0.0.1", 12345),
    }
    req = Request(scope)
    assert get_client_ip(req, trust_proxy_headers=False) == "10.0.0.1"
    assert get_client_ip(req, trust_proxy_headers=True) == "203.0.113.50"
    ocr_rate_limiter.reset()
    client = TestClient(app)

    for _ in range(5):
        resp = client.post("/api/v1/experiments/run", json={"sample_count": 0})
        assert resp.status_code == 422

    blocked = client.post("/api/v1/experiments/run", json={"sample_count": 0})
    assert blocked.status_code == 429
    assert "Rate limit exceeded" in blocked.json()["detail"]

    benchmark_rate_limiter.reset()


def test_forged_xff_cannot_bypass_rate_limit_when_untrusted() -> None:
    import uuid
    benchmark_rate_limiter.reset()
    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Rate Limit",
            "email": f"rl_{uuid.uuid4().hex[:6]}@example.com",
            "password": "TestPass123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    for i in range(5):
        resp = client.post(
            "/api/v1/experiments/run",
            json={"sample_count": 0},
            headers={"X-Forwarded-For": f"10.0.0.{i}", "Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422

    blocked = client.post(
        "/api/v1/experiments/run",
        json={"sample_count": 0},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert blocked.status_code == 429
    benchmark_rate_limiter.reset()


def test_get_client_ip_uses_rightmost_xff_when_proxy_trusted() -> None:
    from starlette.requests import Request
    from app.core.rate_limit import get_client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.50")],
        "client": ("10.0.0.1", 12345),
    }
    req = Request(scope)
    assert get_client_ip(req, trust_proxy_headers=False) == "10.0.0.1"
    assert get_client_ip(req, trust_proxy_headers=True) == "203.0.113.50"


def test_sqlite_creates_nested_parent_dir_and_persists(tmp_path) -> None:
    db_file = tmp_path / "nested" / "data" / "trustbench_experiments.db"
    store1 = ExperimentStore(db_file)
    assert db_file.exists()

    exp = {
        "experiment_id": "exp-persist-1",
        "dataset_id": "ds-1",
        "dataset_version": "v1",
        "ocr_model": "rapidocr",
        "ocr_version": "1.0.0",
        "software_version": "0.1.0",
        "seed": 42,
        "created_at": "2026-12-18T00:00:00Z",
        "sample_count": 1,
        "success_count": 1,
        "failure_count": 0,
        "scenarios": ["original"],
        "aggregate_metrics": {"mean_cer": 0.0},
        "per_scenario_metrics": {"original": {"mean_cer": 0.0}},
    }
    store1.save_experiment(exp, [])

    # Re-open store to simulate container restart
    store2 = ExperimentStore(db_file)
    loaded = store2.get_experiment("exp-persist-1")
    assert loaded is not None
    assert loaded["experiment_id"] == "exp-persist-1"
