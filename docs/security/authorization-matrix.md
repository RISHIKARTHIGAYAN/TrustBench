# TrustBench Endpoint Authorization Matrix

## Authentication Architecture
- **Password Hashing**: `hashlib.scrypt` (`n=16384, r=8, p=1`) with 16-byte random salt and `hmac.compare_digest` verification.
- **Access Tokens**: Short-lived HS256 JWT (`15` minutes default) sent via `Authorization: Bearer <token>`, stored in memory on the frontend (never `localStorage`).
- **Refresh Sessions**: Cryptographically random `secrets.token_urlsafe(48)` stored as SHA-256 hash in SQLite `refresh_tokens`, delivered via `HttpOnly` cookie (`tb_refresh_token`, `path=/api/v1/auth`, `SameSite=lax`, `Secure` configurable via `COOKIE_SECURE`). Rotated on `/api/v1/auth/refresh` and revoked on `/api/v1/auth/logout` and `/api/v1/auth/change-password`.
- **Legacy Data**: Existing records with `workspace_id IS NULL` are preserved and never exposed to newly registered workspaces.

## Endpoint Matrix

| Method | Route | Auth Required | Workspace Isolation | Unauthorized Response |
|---|---|---|---|---|
| GET | `/health` | No | N/A | N/A |
| GET | `/api/v1/ocr/engines` | No | N/A | N/A |
| GET | `/api/v1/ocr/engines/{engine_id}` | No | N/A | N/A |
| POST | `/api/v1/auth/register` | No (rate-limited) | Creates default workspace | 409 / 422 / 429 |
| POST | `/api/v1/auth/login` | No (rate-limited) | Returns user's workspace | 401 / 403 / 429 |
| POST | `/api/v1/auth/refresh` | HttpOnly Cookie | Rotates refresh token | 401 |
| POST | `/api/v1/auth/logout` | Cookie (optional) | Revokes refresh token | 200 |
| GET | `/api/v1/auth/me` | Yes (Bearer JWT) | Returns `AuthContext` | 401 |
| POST | `/api/v1/auth/change-password` | Yes (Bearer JWT) | Revokes user refresh tokens | 400 / 401 / 422 |
| POST | `/api/v1/experiments/run` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 / 404 |
| GET | `/api/v1/experiments` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 |
| GET | `/api/v1/experiments/compare` | Yes (Bearer JWT) | Both IDs verified in `auth.workspace_id` | 401 / 404 |
| GET | `/api/v1/experiments/{experiment_id}` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 / 404 |
| GET | `/api/v1/experiments/{experiment_id}/results` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 / 404 |
| GET | `/api/v1/datasets` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 |
| POST | `/api/v1/datasets` | Yes (Bearer JWT) | Assigned to `auth.workspace_id` | 401 |
| GET | `/api/v1/datasets/{dataset_id}` | Yes (Bearer JWT) | Scoped to `auth.workspace_id` | 401 / 404 |
| GET | `/api/v1/datasets/{dataset_id}/versions` | Yes (Bearer JWT) | Ownership verified | 401 / 404 |
| GET | `/api/v1/datasets/{dataset_id}/versions/{version}` | Yes (Bearer JWT) | Ownership verified | 401 / 404 |
| GET | `/api/v1/datasets/{dataset_id}/samples` | Yes (Bearer JWT) | Ownership verified | 401 / 404 |
| POST | `/api/v1/datasets/{dataset_id}/samples` | Yes (Bearer JWT) | Ownership verified | 401 / 404 |
| POST | `/api/v1/datasets/{dataset_id}/export/{version}` | Yes (Bearer JWT) | Ownership verified | 401 / 404 |
