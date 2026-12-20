"""Integration tests for three-role fresh-session restoration and refresh rotation."""

import uuid
from fastapi.testclient import TestClient

from app.core.auth import hash_password
from app.core.config import get_settings
from app.core.db import ExperimentStore


def test_three_role_fresh_session_restoration_and_rotation(client: TestClient) -> None:
    tag = uuid.uuid4().hex[:6]
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Admin SP", "email": f"adm_sp_{tag}@example.com", "password": "AdminPass1"},
    )
    assert reg.status_code == 201
    ws_id = reg.json()["user"]["workspace_id"]

    store = ExperimentStore(get_settings().database_path)
    now = store._utc_now()
    with store._connect() as conn:
        for name, email, pw, role in [
            ("Eval SP", f"eval_sp_{tag}@example.com", "EvalPass1", "evaluator"),
            ("View SP", f"view_sp_{tag}@example.com", "ViewPass1", "viewer"),
        ]:
            uid = f"usr_{uuid.uuid4().hex[:16]}"
            conn.execute(
                "INSERT INTO users (user_id, full_name, email, password_hash, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', ?, ?)",
                (uid, name, email, hash_password(pw), now, now),
            )
            conn.execute(
                "INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                (ws_id, uid, role, now),
            )

    for email, pw, expected_role in [
        (f"adm_sp_{tag}@example.com", "AdminPass1", "admin"),
        (f"eval_sp_{tag}@example.com", "EvalPass1", "evaluator"),
        (f"view_sp_{tag}@example.com", "ViewPass1", "viewer"),
    ]:
        # 1. Login
        login_res = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
        assert login_res.status_code == 200
        old_refresh = login_res.cookies.get("tb_refresh_token")
        assert old_refresh

        # 2. Simulate fresh app init (no in-memory access token, only HttpOnly cookie)
        client.cookies.set("tb_refresh_token", old_refresh)
        ref1 = client.post("/api/v1/auth/refresh")
        assert ref1.status_code == 200
        tok1 = ref1.json()["access_token"]
        new_refresh = ref1.cookies.get("tb_refresh_token")
        assert new_refresh and new_refresh != old_refresh

        # 3. /me returns correct role & workspace
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok1}"})
        assert me.status_code == 200
        assert me.json()["role"] == expected_role
        assert me.json()["workspace_id"] == ws_id

        # 4. Reuse of old refresh token is rejected
        client.cookies.set("tb_refresh_token", old_refresh)
        reuse = client.post("/api/v1/auth/refresh")
        assert reuse.status_code == 401

        # 5. Second refresh with rotated token succeeds, then logout revokes it
        client.cookies.set("tb_refresh_token", new_refresh)
        ref2 = client.post("/api/v1/auth/refresh")
        assert ref2.status_code == 200
        rotated2 = ref2.cookies.get("tb_refresh_token")
        client.cookies.set("tb_refresh_token", rotated2)
        assert client.post("/api/v1/auth/logout").status_code == 200
        client.cookies.set("tb_refresh_token", rotated2)
        assert client.post("/api/v1/auth/refresh").status_code == 401
