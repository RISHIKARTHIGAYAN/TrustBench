"""Tests for Phase 4: Workspaces, Projects, API Keys, and Usage Analytics."""

import uuid
from fastapi.testclient import TestClient


def _register(client: TestClient, name: str, email: str) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": "Phase4Pass1"},
    )
    assert res.status_code == 201
    data = res.json()
    return data["access_token"], data["user"]["workspace_id"]


def test_workspace_project_apikey_and_usage_lifecycle(client: TestClient) -> None:
    tag = uuid.uuid4().hex[:6]
    token_a, ws_a1 = _register(client, "Alice P4", f"alice_p4_{tag}@example.com")
    token_b, _ = _register(client, "Bob P4", f"bob_p4_{tag}@example.com")

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # 1. Create second workspace for Alice
    ws_res = client.post(
        "/api/v1/workspaces",
        json={"name": "KYC Staging", "description": "Staging evals"},
        headers=headers_a,
    )
    assert ws_res.status_code == 201
    ws_a2 = ws_res.json()["workspace_id"]

    # Bob cannot access Alice's workspace
    assert client.get(f"/api/v1/workspaces/{ws_a2}", headers=headers_b).status_code == 404
    assert (
        client.get(
            "/api/v1/projects",
            headers={**headers_b, "X-Workspace-Id": ws_a2},
        ).status_code
        == 403
    )

    # 2. Create & archive project in ws_a2
    prj_res = client.post(
        "/api/v1/projects",
        json={"name": "Passport Q4"},
        headers={**headers_a, "X-Workspace-Id": ws_a2},
    )
    assert prj_res.status_code == 201
    prj_id = prj_res.json()["project_id"]

    assert (
        client.post(
            f"/api/v1/projects/{prj_id}/archive",
            headers={**headers_a, "X-Workspace-Id": ws_a2},
        ).status_code
        == 200
    )

    # 3. Create API key in ws_a1, verify raw_key shown once & not in list
    key_res = client.post(
        "/api/v1/api-keys",
        json={"name": "CI Key", "scopes": ["experiments:read", "datasets:read"], "expires_in_days": 30},
        headers={**headers_a, "X-Workspace-Id": ws_a1},
    )
    assert key_res.status_code == 201
    key_data = key_res.json()
    assert key_data["raw_key"].startswith("tb_live_")
    key_id = key_data["key_id"]

    listed_keys = client.get("/api/v1/api-keys", headers={**headers_a, "X-Workspace-Id": ws_a1}).json()
    assert all("raw_key" not in k for k in listed_keys)

    # Revoke key
    assert client.post(f"/api/v1/api-keys/{key_id}/revoke", headers={**headers_a, "X-Workspace-Id": ws_a1}).status_code == 200

    # 4. Usage summary & activity
    summary = client.get("/api/v1/usage/summary", headers={**headers_a, "X-Workspace-Id": ws_a1})
    assert summary.status_code == 200
    assert summary.json()["workspace_id"] == ws_a1
    activity = client.get("/api/v1/usage/activity", headers={**headers_a, "X-Workspace-Id": ws_a1})
    assert activity.status_code == 200
    assert any(ev["event_type"] == "api_key_created" for ev in activity.json())
