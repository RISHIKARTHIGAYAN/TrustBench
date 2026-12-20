"""Authentication, session, and account management endpoints."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.auth import (
    AuthContext,
    create_access_token,
    generate_refresh_token,
    get_current_user,
    hash_password,
    hash_refresh_token,
    normalize_email,
    validate_password_strength,
    verify_password,
)
from app.core.config import Settings, get_settings
from app.core.db import ExperimentStore

auth_router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "tb_refresh_token"
_AUTH_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def _limit_auth_requests(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = [t for t in _AUTH_RATE_BUCKETS[client_ip] if now - t < 60.0]
    if len(bucket) >= 20:
        raise HTTPException(status_code=429, detail="Too many authentication attempts. Try again shortly.")
    bucket.append(now)
    _AUTH_RATE_BUCKETS[client_ip] = bucket


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserProfileResponse(BaseModel):
    user_id: str
    full_name: str
    email: str
    workspace_id: str
    workspace_name: str
    role: str = "admin"


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )


def _issue_session(
    response: Response,
    store: ExperimentStore,
    user_id: str,
    full_name: str,
    email: str,
    workspace_id: str,
    workspace_name: str,
    settings: Settings,
) -> AuthTokenResponse:
    access_token = create_access_token(user_id=user_id, workspace_id=workspace_id, settings=settings)
    raw_refresh = generate_refresh_token()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    ).isoformat()
    store.save_refresh_token(
        token_id=f"rt_{uuid.uuid4().hex[:16]}",
        user_id=user_id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=expires_at,
    )
    _set_refresh_cookie(response, raw_refresh, settings)
    return AuthTokenResponse(
        access_token=access_token,
        user=UserProfileResponse(
            user_id=user_id,
            full_name=full_name,
            email=email,
            workspace_id=workspace_id,
            workspace_name=workspace_name,
        ),
    )


@auth_router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_limit_auth_requests)],
)
def register(
    payload: RegisterRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    email = normalize_email(payload.email)
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    validate_password_strength(payload.password)

    store = ExperimentStore(settings.database_path)
    if store.get_user_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user_id = f"usr_{uuid.uuid4().hex[:16]}"
    workspace_id = f"ws_{uuid.uuid4().hex[:16]}"
    first_name = payload.full_name.strip().split()[0] or "Default"
    workspace_name = f"{first_name}'s Workspace"

    created = store.create_user_with_workspace(
        user_id=user_id,
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
        workspace_id=workspace_id,
        workspace_name=workspace_name,
    )
    return _issue_session(
        response=response,
        store=store,
        user_id=created["user_id"],
        full_name=created["full_name"],
        email=created["email"],
        workspace_id=created["workspace_id"],
        workspace_name=created["workspace_name"],
        settings=settings,
    )


@auth_router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(_limit_auth_requests)],
)
def login(
    payload: LoginRequest,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    email = normalize_email(payload.email)
    store = ExperimentStore(settings.database_path)
    user = store.get_user_by_email(email)
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if user.get("status") != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is disabled.",
        )
    store.update_last_login(user["user_id"])
    return _issue_session(
        response=response,
        store=store,
        user_id=user["user_id"],
        full_name=user["full_name"],
        email=user["email"],
        workspace_id=user["workspace_id"],
        workspace_name=user.get("workspace_name") or "Workspace",
        settings=settings,
    )


@auth_router.post("/refresh", response_model=AuthTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No refresh session.")

    token_hash = hash_refresh_token(raw_token)
    store = ExperimentStore(settings.database_path)
    record = store.get_refresh_token(token_hash)
    if not record or record.get("revoked_at") is not None:
        _clear_refresh_cookie(response, settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh session.")

    if datetime.now(timezone.utc) >= datetime.fromisoformat(record["expires_at"]):
        store.revoke_refresh_token(token_hash)
        _clear_refresh_cookie(response, settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session expired.")

    user = store.get_user_by_id(record["user_id"])
    if not user or user.get("status") != "active":
        _clear_refresh_cookie(response, settings)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable.")

    # Rotate refresh token (prevent reuse)
    store.revoke_refresh_token(token_hash)
    return _issue_session(
        response=response,
        store=store,
        user_id=user["user_id"],
        full_name=user["full_name"],
        email=user["email"],
        workspace_id=user["workspace_id"],
        workspace_name=user.get("workspace_name") or "Workspace",
        settings=settings,
    )


@auth_router.post("/logout")
def logout(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    raw_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if raw_token:
        store = ExperimentStore(settings.database_path)
        store.revoke_refresh_token(hash_refresh_token(raw_token))
    _clear_refresh_cookie(response, settings)
    return {"ok": True}


@auth_router.get("/me", response_model=UserProfileResponse)
def get_me(auth: AuthContext = Depends(get_current_user)) -> UserProfileResponse:
    return UserProfileResponse(
        user_id=auth.user_id,
        full_name=auth.full_name,
        email=auth.email,
        workspace_id=auth.workspace_id,
        workspace_name=auth.workspace_name,
        role=auth.role,
    )


@auth_router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    store = ExperimentStore(settings.database_path)
    user = store.get_user_by_id(auth.user_id)
    if not user or not verify_password(payload.current_password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    validate_password_strength(payload.new_password)
    store.update_user_password(auth.user_id, hash_password(payload.new_password))
    _clear_refresh_cookie(response, settings)
    return {"ok": True}
