# TrustBench API Key Authentication

## Overview
TrustBench supports workspace-scoped API keys (`tb_live_...`) for programmatic machine-to-machine access.

## Key Generation & Storage
- Keys are generated with `secrets.token_urlsafe(32)` and prefixed with `tb_live_`.
- Only the SHA-256 hash (`key_hash`) and a 15-character display prefix (`key_prefix`) are persisted in SQLite (`api_keys`).
- The full `raw_key` is returned **once** at creation (`POST /api/v1/api-keys`) and is never retrievable again.

## Authentication Header
```http
Authorization: Bearer tb_live_<your_api_key>
```

## Supported Scopes
- `ocr:read`
- `ocr:analyze`
- `datasets:read`
- `datasets:write`
- `experiments:read`
- `experiments:run`
- `reports:read`

## Revocation & Expiration
- Keys can be revoked at any time via `POST /api/v1/api-keys/{key_id}/revoke`.
- Expired or revoked keys are rejected with `401 Unauthorized`.
- Keys lacking the required endpoint scope are rejected with `403 Forbidden`.
