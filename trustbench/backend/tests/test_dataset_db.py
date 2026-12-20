"""Regression and functional tests for ExperimentStore dataset operations."""

import pytest
from app.core.db import ExperimentStore


def test_utc_now_does_not_recurse(tmp_path):
    store = ExperimentStore(tmp_path / "test.db")
    ts = store._utc_now()
    assert isinstance(ts, str)
    assert "T" in ts


def test_dataset_crud_and_version_immutability(tmp_path):
    store = ExperimentStore(tmp_path / "test.db")
    ds = store.create_dataset(
        dataset_id="ds-1",
        name="Test Dataset",
        description="desc",
        category="kyc",
        provenance_metadata={"src": "pytest"},
    )
    assert ds["dataset_id"] == "ds-1"
    assert store.get_dataset("ds-1")["name"] == "Test Dataset"
    assert len(store.list_datasets()) == 1

    store.add_samples("ds-1", "1.0.0", [{"sample_id": "s1", "ground_truth_fields": {"name": "Alice"}}])
    store.add_samples("ds-1", "1.0.1", [{"sample_id": "s2", "ground_truth_fields": {"name": "Bob"}}])
    assert len(store.list_dataset_samples("ds-1", "1.0.1")) == 1

    arch = store.archive_dataset("ds-1")
    assert arch["archived_status"] == 1


def test_dataset_export_import_round_trip_and_tamper_checks(tmp_path):
    src_store = ExperimentStore(tmp_path / "src.db")
    src_store.create_dataset(
        dataset_id="ds-exp",
        name="Exportable",
        description="desc",
        category="kyc",
        provenance_metadata={},
    )
    src_store.add_samples(
        "ds-exp",
        "1.0.1",
        [{"sample_id": "s1", "fields": {"name": "Alice", "dob": "1990-01-01"}}],
    )
    manifest = src_store.export_dataset_version("ds-exp", "1.0.1")
    assert manifest["sample_count"] == 1
    assert manifest["content_hash"]

    # Round-trip import into a separate DB
    dst_store = ExperimentStore(tmp_path / "dst.db")
    imp = dst_store.import_dataset_manifest(manifest, storage_root=tmp_path)
    assert imp["success"] is True
    assert imp["imported_sample_count"] == 1
    assert imp["content_hash"] == manifest["content_hash"]

    # Missing content_hash rejected
    no_hash = dict(manifest)
    no_hash["content_hash"] = ""
    with pytest.raises(ValueError, match="missing content_hash"):
        dst_store.import_dataset_manifest(no_hash, storage_root=tmp_path)

    # Tampered ground-truth rejected
    tampered = dict(manifest)
    tampered["samples"] = [{"sample_id": "s1", "ground_truth_fields": {"name": "Eve", "dob": "1990-01-01"}}]
    with pytest.raises(ValueError, match="content hash mismatch"):
        dst_store.import_dataset_manifest(tampered, storage_root=tmp_path)


def test_dataset_import_path_safety_and_malformed_manifest(tmp_path):
    store = ExperimentStore(tmp_path / "safe.db")

    with pytest.raises(ValueError, match="dataset_id"):
        store.import_dataset_manifest({"samples": []}, storage_root=tmp_path)

    # Path traversal with ../
    bad_rel = {
        "dataset_id": "ds-bad",
        "version": "1.0.0",
        "content_hash": "0" * 64,
        "samples": [{"sample_id": "s1", "image_reference": "../../etc/passwd", "ground_truth_fields": {}}],
    }
    # Compute matching hash so path check is reached
    bad_rel["content_hash"] = store._compute_content_hash(["s1:"])
    with pytest.raises(ValueError, match="path traversal"):
        store.import_dataset_manifest(bad_rel, storage_root=tmp_path)


def test_dataset_import_partial_rollback(tmp_path):
    store = ExperimentStore(tmp_path / "rollback.db")
    bad_manifest = {
        "dataset_id": "ds-rollback",
        "version": "1.0.0",
        "content_hash": store._compute_content_hash(["s1:", "s2:"]),
        "samples": [
            {"sample_id": "s1", "ground_truth_fields": {}},
            {"sample_id": "s2", "image_reference": "../../etc/passwd", "ground_truth_fields": {}},
        ],
    }
    with pytest.raises(ValueError, match="path traversal"):
        store.import_dataset_manifest(bad_manifest, storage_root=tmp_path)
    assert store.get_dataset("ds-rollback") is None


def test_dataset_import_symlink_escape(tmp_path):
    import os
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    storage = tmp_path / "storage"
    storage.mkdir()
    link_path = storage / "escape.png"
    try:
        os.symlink(outside, link_path)
    except OSError:
        pytest.skip("Symlink creation not permitted in this Windows environment")
    store = ExperimentStore(tmp_path / "symlink.db")
    manifest = {
        "dataset_id": "ds-sym",
        "version": "1.0.0",
        "content_hash": store._compute_content_hash(["s1:"]),
        "samples": [{"sample_id": "s1", "image_reference": "escape.png", "ground_truth_fields": {}}],
    }
    with pytest.raises(ValueError, match="escapes storage root"):
        store.import_dataset_manifest(manifest, storage_root=storage)


def test_dataset_backed_benchmark_api_validation(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.config import Settings, get_settings

    db_file = tmp_path / "api_bench.db"
    test_settings = Settings(database_path=str(db_file))
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        import uuid
        client = TestClient(app)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "DS Val",
                "email": f"dsval_{uuid.uuid4().hex[:6]}@example.com",
                "password": "TestPass123",
            },
        )
        assert reg.status_code == 201
        auth_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        # Missing dataset should return 404 (not found in workspace)
        resp = client.post(
            "/api/v1/experiments/run",
            json={"ocr_model": "rapidocr", "dataset_id": "nonexistent", "dataset_version": "1.0.0"},
            headers=auth_headers,
        )
        assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_dataset_backed_genuine_rapidocr_e2e(tmp_path):
    import cv2
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.config import Settings, get_settings
    from app.engines.synthetic_docs import generate_synthetic_dataset

    db_file = tmp_path / "e2e_bench.db"
    test_settings = Settings(database_path=str(db_file))
    store = ExperimentStore(db_file)
    store.create_dataset(
        dataset_id="ds-e2e",
        name="E2E KYC Dataset",
        description="Genuine RapidOCR E2E test",
        category="kyc",
        provenance_metadata={},
    )

    synth_samples = generate_synthetic_dataset(count=2, seed=7)
    db_samples = []
    for s in synth_samples:
        img_path = tmp_path / f"{s.sample_id}.png"
        cv2.imwrite(str(img_path), s.image_bgr)
        db_samples.append(
            {
                "sample_id": s.sample_id,
                "image_reference": str(img_path),
                "fields": s.fields,
            }
        )

    store.add_samples("ds-e2e", "1.0.1", db_samples)

    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        import uuid
        client = TestClient(app)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "DS E2E",
                "email": f"dse2e_{uuid.uuid4().hex[:6]}@example.com",
                "password": "TestPass123",
            },
        )
        assert reg.status_code == 201
        auth_data = reg.json()
        store.set_dataset_workspace("ds-e2e", auth_data["user"]["workspace_id"])
        resp = client.post(
            "/api/v1/experiments/run",
            json={
                "ocr_model": "rapidocr",
                "dataset_id": "ds-e2e",
                "dataset_version": "1.0.1",
                "scenarios": [{"name": "original", "scenario_type": "original", "params": {}}],
            },
            headers={"Authorization": f"Bearer {auth_data['access_token']}"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["dataset_id"] == "ds-e2e"
        assert data["dataset_version"] == "1.0.1"
        assert data["sample_count"] == 2

        res_resp = client.get(
            f"/api/v1/experiments/{data['experiment_id']}/results",
            headers={"Authorization": f"Bearer {auth_data['access_token']}"},
        )
        assert res_resp.status_code == 200
        results = res_resp.json()
        assert len(results) == 2
        assert all(r["success"] for r in results)
        assert all("cer" in r and "wer" in r for r in results)

        get_resp = client.get(
            f"/api/v1/experiments/{data['experiment_id']}",
            headers={"Authorization": f"Bearer {auth_data['access_token']}"},
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["experiment_id"] == data["experiment_id"]
    finally:
        app.dependency_overrides.clear()
