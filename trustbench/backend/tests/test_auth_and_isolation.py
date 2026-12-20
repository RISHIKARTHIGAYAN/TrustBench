"""Tests for authentication, session lifecycle, and multi-tenant workspace isolation."""

from fastapi.testclient import TestClient


def _register(client: TestClient, name: str, email: str, password: str = "Secret123"):
    return client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )


def test_register_login_me_and_duplicate_rejection(client: TestClient) -> None:
    import uuid
    tag = uuid.uuid4().hex[:6]
    email = f"Alice_{tag}@Example.com"
    res = _register(client, "Alice Smith", email, "StrongPass1")
    assert res.status_code == 201
    data = res.json()
    assert data["access_token"]
    assert data["user"]["email"] == email.lower()
    assert data["user"]["workspace_id"].startswith("ws_")

    # Duplicate email rejected
    dup = _register(client, "Alice Two", email.lower(), "StrongPass1")
    assert dup.status_code == 409

    # Login with wrong password fails with generic 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": email.lower(), "password": "WrongPassword9"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["detail"] == "Invalid email or password."

    # Login with valid password succeeds
    ok_login = client.post(
        "/api/v1/auth/login",
        json={"email": email.lower(), "password": "StrongPass1"},
    )
    assert ok_login.status_code == 200
    token = ok_login.json()["access_token"]

    # /me requires valid token
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code
        == 401
    )
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email.lower()


def test_refresh_rotation_change_password_and_logout(client: TestClient) -> None:
    import uuid
    email = f"bob_{uuid.uuid4().hex[:6]}@example.com"
    res = _register(client, "Bob Jones", email, "BobPass123")
    assert res.status_code == 201
    token1 = res.json()["access_token"]

    # Refresh rotates cookie and issues new access token
    ref = client.post("/api/v1/auth/refresh")
    assert ref.status_code == 200
    token2 = ref.json()["access_token"]
    assert token2

    # Change password revokes refresh tokens
    chg = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "BobPass123", "new_password": "NewBobPass1"},
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert chg.status_code == 200

    # Old password no longer works
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "BobPass123"},
        ).status_code
        == 401
    )

    # New password works, then logout invalidates refresh cookie
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "NewBobPass1"},
    )
    assert login2.status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert token1 != ""


def test_unauthenticated_and_cross_workspace_isolation(client: TestClient) -> None:
    # Unauthenticated access to protected endpoints is rejected
    assert client.get("/api/v1/experiments").status_code == 401

    import uuid
    tag = uuid.uuid4().hex[:6]
    # Register User A and User B
    res_a = _register(client, "User A", f"usera_{tag}@example.com", "UserAPass1")
    token_a = res_a.json()["access_token"]

    res_b = _register(client, "User B", f"userb_{tag}@example.com", "UserBPass1")
    token_b = res_b.json()["access_token"]

    # Both have isolated empty experiment lists initially
    list_a = client.get("/api/v1/experiments", headers={"Authorization": f"Bearer {token_a}"})
    list_b = client.get("/api/v1/experiments", headers={"Authorization": f"Bearer {token_b}"})
    assert list_a.status_code == 200 and list_a.json() == []
    assert list_b.status_code == 200 and list_b.json() == []


def test_validation_and_dataset_cross_tenant_isolation(client: TestClient) -> None:
    import uuid

    # Invalid email & weak password rejected
    assert _register(client, "Bad Email", "not-an-email", "StrongPass1").status_code == 422
    assert _register(client, "Weak Pass", "weak@example.com", "short").status_code == 422

    # Unauthenticated dataset & compare requests rejected
    assert client.get("/api/v1/datasets").status_code == 401
    assert client.post("/api/v1/datasets", json={"name": "unauth"}).status_code == 401
    assert client.get("/api/v1/experiments/compare?baseline_id=a&candidate_id=b").status_code == 401

    tag = uuid.uuid4().hex[:6]
    token_a = _register(client, "Tenant A", f"ta_{tag}@example.com", "TenantAPass1").json()["access_token"]
    token_b = _register(client, "Tenant B", f"tb_{tag}@example.com", "TenantBPass1").json()["access_token"]

    # Tenant A creates a dataset
    ds_id = f"ds_{tag}"
    create_res = client.post(
        "/api/v1/datasets",
        json={"dataset_id": ds_id, "name": "Tenant A Corpus", "category": "kyc"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert create_res.status_code == 200

    # Tenant A can see it; Tenant B cannot
    assert any(d["dataset_id"] == ds_id for d in client.get("/api/v1/datasets", headers={"Authorization": f"Bearer {token_a}"}).json())
    assert not any(d["dataset_id"] == ds_id for d in client.get("/api/v1/datasets", headers={"Authorization": f"Bearer {token_b}"}).json())

    # Tenant B cannot access Tenant A's dataset, versions, samples, or export
    assert client.get(f"/api/v1/datasets/{ds_id}", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/versions", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/versions/1.0.0", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.get(f"/api/v1/datasets/{ds_id}/samples", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert client.post(f"/api/v1/datasets/{ds_id}/export/1.0.0", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
