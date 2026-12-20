"""Authentication, password hashing, JWT, and workspace context helpers."""

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings
from app.core.db import ExperimentStore

_EPHEMERAL_FALLBACK_KEY = secrets.token_urlsafe(32)


def _get_signing_key(settings: Settings) -> bytes:
    secret = settings.auth_secret_key or _EPHEMERAL_FALLBACK_KEY
    return secret.encode("utf-8")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 8 characters long.",
        )
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must contain at least one letter and one number.",
        )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(derived).decode("ascii")
    return f"scrypt$16384$8$1${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        parts = stored_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
        expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_access_token(
    user_id: str,
    workspace_id: str,
    settings: Settings,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.access_token_expire_minutes)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "wid": workspace_id,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(_get_signing_key(settings), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(_get_signing_key(settings), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if payload.get("type") != "access":
            raise ValueError("Invalid token type")
        exp = payload.get("exp")
        if not isinstance(exp, int) or datetime.now(timezone.utc).timestamp() >= exp:
            raise ValueError("Token expired")
        if not payload.get("sub") or not payload.get("wid"):
            raise ValueError("Missing claims")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {
        "datasets:read",
        "datasets:write",
        "datasets:delete",
        "benchmarks:run",
        "experiments:read",
        "reports:export",
        "projects:create",
        "projects:update",
        "projects:archive",
        "members:read",
        "members:manage",
        "workspace:manage",
        "api_keys:manage",
        "usage:read",
    },
    "evaluator": {
        "datasets:read",
        "datasets:write",
        "benchmarks:run",
        "experiments:read",
        "reports:export",
        "projects:create",
        "projects:update",
        "members:read",
        "usage:read",
    },
    "viewer": {
        "datasets:read",
        "experiments:read",
        "reports:export",
        "members:read",
        "usage:read",
    },
}


def normalize_role(role: str | None) -> str:
    if not role:
        return "viewer"
    r = role.strip().lower()
    if r == "owner":
        return "admin"
    return r if r in ROLE_PERMISSIONS else "viewer"


def check_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(normalize_role(role), set())


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    email: str
    full_name: str
    workspace_id: str
    workspace_name: str
    role: str = "admin"


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(token, settings)
    store = ExperimentStore(settings.database_path)
    user = store.get_user_by_id(str(payload["sub"]))
    if not user or user.get("status") != "active":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive or unavailable.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    requested_ws = request.headers.get("X-Workspace-Id", "").strip()
    if requested_ws:
        membership = store.get_user_workspace_membership(user["user_id"], requested_ws)
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this workspace.",
            )
        workspace_id = membership["workspace_id"]
        workspace_name = membership["name"]
        role = normalize_role(membership.get("role"))
    else:
        workspace_id = user.get("workspace_id") or str(payload["wid"])
        workspace_name = user.get("workspace_name") or "Workspace"
        role = normalize_role(user.get("role"))
    return AuthContext(
        user_id=user["user_id"],
        email=user["email"],
        full_name=user["full_name"],
        workspace_id=workspace_id,
        workspace_name=workspace_name,
        role=role,
    )


def require_workspace_permission(permission: str):
    """FastAPI dependency enforcing RBAC permission in the active workspace."""

    def _dep(auth: AuthContext = Depends(get_current_user)) -> AuthContext:
        if not check_permission(auth.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{auth.role}' lacks permission '{permission}'.",
            )
        return auth

    return _dep


SUPPORTED_API_KEY_SCOPES = {
    "ocr:read",
    "ocr:analyze",
    "datasets:read",
    "datasets:write",
    "experiments:read",
    "experiments:run",
    "reports:read",
}


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, key_prefix, key_hash)."""
    raw = f"tb_live_{secrets.token_urlsafe(32)}"
    prefix = raw[:15]
    key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def require_auth_or_api_key(required_scope: str):
    """Dependency allowing either a valid user JWT or a scoped API key."""

    def _dependency(
        request: Request,
        settings: Settings = Depends(get_settings),
    ) -> AuthContext:
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = auth_header[7:].strip()
        if token.startswith("tb_live_"):
            store = ExperimentStore(settings.database_path)
            key_record = store.get_api_key_by_hash(hash_api_key(token))
            if not key_record or key_record.get("status") != "active":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or revoked API key.",
                )
            exp = key_record.get("expires_at")
            if exp and datetime.now(timezone.utc) >= datetime.fromisoformat(exp):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="API key expired.",
                )
            if required_scope not in key_record.get("scopes", []):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"API key lacks required scope: {required_scope}.",
                )
            user = store.get_user_by_id(key_record["created_by_user_id"])
            if not user or user.get("status") != "active":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Associated account is inactive.",
                )
            store.touch_api_key_last_used(key_record["key_id"])
            return AuthContext(
                user_id=user["user_id"],
                email=user["email"],
                full_name=user["full_name"],
                workspace_id=key_record["workspace_id"],
                workspace_name="API Key Workspace",
            )
        return get_current_user(request, settings)

    return _dependency
