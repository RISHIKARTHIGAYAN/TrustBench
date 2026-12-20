"""Workspace, Project, API Key, and Usage Analytics endpoints."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import (
    AuthContext,
    SUPPORTED_API_KEY_SCOPES,
    generate_api_key,
    get_current_user,
    require_workspace_permission,
)
from app.core.config import Settings, get_settings
from app.core.db import ExperimentStore

saas_router = APIRouter(prefix="/api/v1", tags=["SaaS Management"])


# --- Workspaces ---

class WorkspaceCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


@saas_router.get("/workspaces")
def list_workspaces(
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    store = ExperimentStore(settings.database_path)
    return store.list_user_workspaces(auth.user_id)


@saas_router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreateRequest,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    ws_id = f"ws_{uuid.uuid4().hex[:16]}"
    ws = store.create_workspace(
        workspace_id=ws_id,
        name=payload.name,
        owner_user_id=auth.user_id,
        description=payload.description,
    )
    store.record_usage_event(ws_id, "workspace_created", user_id=auth.user_id, resource_id=ws_id)
    return ws


@saas_router.get("/workspaces/{workspace_id}")
def get_workspace(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    ws = store.get_user_workspace_membership(auth.user_id, workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return ws


@saas_router.patch("/workspaces/{workspace_id}")
def update_workspace(
    workspace_id: str,
    payload: WorkspaceUpdateRequest,
    auth: AuthContext = Depends(require_workspace_permission("workspace:manage")),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    if workspace_id != auth.workspace_id:
        ws = store.get_user_workspace_membership(auth.user_id, workspace_id)
        if not ws:
            raise HTTPException(status_code=404, detail="Workspace not found.")
        if (ws.get("role") or "").lower() not in ("admin", "owner"):
            raise HTTPException(status_code=403, detail="Only workspace admins can update settings.")
    updated = store.update_workspace(workspace_id, payload.name, payload.description)
    if not updated:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return updated


@saas_router.get("/workspaces/{workspace_id}/members")
def list_workspace_members(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    store = ExperimentStore(settings.database_path)
    if not store.get_user_workspace_membership(auth.user_id, workspace_id):
        raise HTTPException(status_code=404, detail="Workspace not found.")
    return store.list_workspace_members(workspace_id)


# --- Projects ---

class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class MemberRoleUpdateRequest(BaseModel):
    role: str = Field(..., pattern="^(admin|evaluator|viewer)$")


@saas_router.patch("/workspaces/{workspace_id}/members/{target_user_id}")
def update_workspace_member_role(
    workspace_id: str,
    target_user_id: str,
    payload: MemberRoleUpdateRequest,
    auth: AuthContext = Depends(require_workspace_permission("members:manage")),
    settings: Settings = Depends(get_settings),
) -> dict:
    if workspace_id != auth.workspace_id:
        raise HTTPException(status_code=403, detail="Active workspace mismatch.")
    store = ExperimentStore(settings.database_path)
    try:
        updated = store.update_workspace_member_role(workspace_id, target_user_id, payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Workspace member not found.")
    return updated


@saas_router.get("/projects")
def list_projects(
    status_filter: str | None = Query(None, pattern="^(active|archived)$"),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    store = ExperimentStore(settings.database_path)
    return store.list_projects(auth.workspace_id, status_filter=status_filter)


@saas_router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    auth: AuthContext = Depends(require_workspace_permission("projects:create")),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    proj_id = f"prj_{uuid.uuid4().hex[:16]}"
    proj = store.create_project(
        project_id=proj_id,
        workspace_id=auth.workspace_id,
        name=payload.name,
        description=payload.description,
    )
    store.record_usage_event(auth.workspace_id, "project_created", user_id=auth.user_id, resource_id=proj_id)
    return proj


@saas_router.get("/projects/{project_id}")
def get_project(
    project_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    proj = store.get_project(project_id, auth.workspace_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return proj


@saas_router.patch("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdateRequest,
    auth: AuthContext = Depends(require_workspace_permission("projects:update")),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    updated = store.update_project(project_id, auth.workspace_id, name=payload.name, description=payload.description)
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found.")
    return updated


@saas_router.post("/projects/{project_id}/archive")
def archive_project(
    project_id: str,
    auth: AuthContext = Depends(require_workspace_permission("projects:archive")),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    updated = store.update_project(project_id, auth.workspace_id, status="archived")
    if not updated:
        raise HTTPException(status_code=404, detail="Project not found.")
    store.record_usage_event(auth.workspace_id, "project_archived", user_id=auth.user_id, resource_id=project_id)
    return updated


# --- API Keys ---

class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=lambda: ["experiments:read", "datasets:read"])
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


@saas_router.get("/api-keys")
def list_api_keys(
    auth: AuthContext = Depends(require_workspace_permission("api_keys:manage")),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    store = ExperimentStore(settings.database_path)
    return store.list_api_keys(auth.workspace_id)


@saas_router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreateRequest,
    auth: AuthContext = Depends(require_workspace_permission("api_keys:manage")),
    settings: Settings = Depends(get_settings),
) -> dict:
    invalid_scopes = [s for s in payload.scopes if s not in SUPPORTED_API_KEY_SCOPES]
    if invalid_scopes:
        raise HTTPException(status_code=422, detail=f"Unsupported scopes: {', '.join(invalid_scopes)}")
    if not payload.scopes:
        raise HTTPException(status_code=422, detail="At least one scope is required.")

    raw_key, prefix, key_hash = generate_api_key()
    expires_at = (
        (datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)).isoformat()
        if payload.expires_in_days
        else None
    )
    key_id = f"key_{uuid.uuid4().hex[:16]}"
    store = ExperimentStore(settings.database_path)
    created = store.create_api_key(
        key_id=key_id,
        workspace_id=auth.workspace_id,
        created_by_user_id=auth.user_id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        expires_at=expires_at,
    )
    store.record_usage_event(auth.workspace_id, "api_key_created", user_id=auth.user_id, resource_id=key_id)
    # Return raw_key ONCE at creation; never persisted or returned again
    return {**created, "raw_key": raw_key}


@saas_router.post("/api-keys/{key_id}/revoke")
def revoke_api_key(
    key_id: str,
    auth: AuthContext = Depends(require_workspace_permission("api_keys:manage")),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    store = ExperimentStore(settings.database_path)
    revoked = store.revoke_api_key(key_id, auth.workspace_id)
    if not revoked:
        raise HTTPException(status_code=404, detail="Active API key not found.")
    store.record_usage_event(auth.workspace_id, "api_key_revoked", user_id=auth.user_id, resource_id=key_id)
    return {"ok": True}


# --- Usage Analytics ---

@saas_router.get("/usage/summary")
def get_usage_summary(
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    return store.get_usage_summary(auth.workspace_id)


@saas_router.get("/usage/activity")
def get_usage_activity(
    limit: int = Query(50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    store = ExperimentStore(settings.database_path)
    return store.list_usage_activity(auth.workspace_id, limit=limit)
