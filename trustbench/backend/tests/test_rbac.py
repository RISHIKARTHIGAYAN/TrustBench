"""Tests for Role-Based Access Control (admin, evaluator, viewer)."""

import uuid
from fastapi.testclient import TestClient

from app.core.auth import hash_password
from app.core.config import get_settings
from app.core.db import ExperimentStore


def _setup_three_roles(client: TestClient):
    tag = uuid.uuid4().hex[:6]
    # Register admin (creates default workspace)
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Admin User", "email": f"adm_{tag}@example.com", "password": "AdminPass1"},
    )
    assert reg.status_code == 201
    admin_token = reg.json()["access_token"]
    ws_id = reg.json()["user"]["workspace_id"]

    # Add evaluator and viewer to the same workspace via store
    store = ExperimentStore(get_settings().database_path)
    now = store._utc_now()
    eval_id = f"usr_{uuid.uuid4().hex[:16]}"
    view_id = f"usr_{uuid.uuid4().hex[:16]}"
    with store._connect() as conn:
        for uid, name, email, pw, role in [
            (eval_id, "Eval User", f"eval_{tag}@example.com", "EvalPass1", "evaluator"),
            (view_id, "View User", f"view_{tag}@example.com", "ViewPass1", "viewer"),
        ]:
            conn.execute(
                "INSERT INTO users (user_id, full_name, email, password_hash, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', ?, ?)",
                (uid, name, email, hash_password(pw), now, now),
            )
            conn.execute(
                "INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                (ws_id, uid, role, now),
            )

    eval_token = client.post(
        "/api/v1/auth/login",
        json={"email": f"eval_{tag}@example.com", "password": "EvalPass1"},
    ).json()["access_token"]
    view_token = client.post(
        "/api/v1/auth/login",
        json={"email": f"view_{tag}@example.com", "password": "ViewPass1"},
    ).json()["access_token"]

    return ws_id, admin_token, eval_token, view_token, eval_id


def test_rbac_admin_evaluator_viewer_enforcement(client: TestClient) -> None:
    ws_id, admin_tok, eval_tok, view_tok, eval_id = _setup_three_roles(client)
    h_admin = {"Authorization": f"Bearer {admin_tok}", "X-Workspace-Id": ws_id}
    h_eval = {"Authorization": f"Bearer {eval_tok}", "X-Workspace-Id": ws_id}
    h_view = {"Authorization": f"Bearer {view_tok}", "X-Workspace-Id": ws_id}

    # Viewer can read, but cannot write/run/manage
    assert client.get("/api/v1/experiments", headers=h_view).status_code == 200
    assert client.get("/api/v1/datasets", headers=h_view).status_code == 200
    assert client.post("/api/v1/datasets", json={"name": "Blocked"}, headers=h_view).status_code == 403
    assert client.post("/api/v1/projects", json={"name": "Blocked"}, headers=h_view).status_code == 403
    assert client.post("/api/v1/experiments/run", json={"ocr_model": "rapidocr", "sample_count": 1}, headers=h_view).status_code == 403
    assert client.get("/api/v1/api-keys", headers=h_view).status_code == 403

    # Evaluator can create projects & datasets, but cannot manage API keys or archive projects
    prj = client.post("/api/v1/projects", json={"name": "Eval Project"}, headers=h_eval)
    assert prj.status_code == 201
    prj_id = prj.json()["project_id"]
    assert client.post(f"/api/v1/projects/{prj_id}/archive", headers=h_eval).status_code == 403
    assert client.get("/api/v1/api-keys", headers=h_eval).status_code == 403
    assert client.patch(f"/api/v1/workspaces/{ws_id}/members/{eval_id}", json={"role": "admin"}, headers=h_eval).status_code == 403

    # Admin can archive project, manage API keys, and change member roles
    assert client.post(f"/api/v1/projects/{prj_id}/archive", headers=h_admin).status_code == 200
    assert client.get("/api/v1/api-keys", headers=h_admin).status_code == 200
    assert client.patch(f"/api/v1/workspaces/{ws_id}/members/{eval_id}", json={"role": "viewer"}, headers=h_admin).status_code == 200


def test_last_admin_protection_and_cross_workspace_role_isolation(client: TestClient) -> None:
    ws_a, admin_tok, _, view_tok, _ = _setup_three_roles(client)
    h_admin_a = {"Authorization": f"Bearer {admin_tok}", "X-Workspace-Id": ws_a}
    h_view_a = {"Authorization": f"Bearer {view_tok}", "X-Workspace-Id": ws_a}

    # Admin cannot demote themselves if they are the last admin
    me_admin = client.get("/api/v1/auth/me", headers=h_admin_a).json()
    demote_last = client.patch(
        f"/api/v1/workspaces/{ws_a}/members/{me_admin['user_id']}",
        json={"role": "viewer"},
        headers=h_admin_a,
    )
    assert demote_last.status_code == 400

    # Viewer creates their own workspace B (becomes admin of B), but remains viewer in A
    ws_b_res = client.post(
        "/api/v1/workspaces",
        json={"name": "Viewer Own WS"},
        headers={"Authorization": f"Bearer {view_tok}"},
    )
    assert ws_b_res.status_code == 201
    ws_b = ws_b_res.json()["workspace_id"]

    assert client.get("/api/v1/api-keys", headers={"Authorization": f"Bearer {view_tok}", "X-Workspace-Id": ws_b}).status_code == 200
    assert client.get("/api/v1/api-keys", headers=h_view_a).status_code == 403
