# TrustBench Security Audit

## Implemented Controls
- **Password Hashing**: `hashlib.scrypt` (`n=16384, r=8, p=1`) with 16-byte random salt and `hmac.compare_digest`.
- **JWT & Refresh Sessions**: 15-minute HS256 JWTs stored in memory on the frontend; 7-day `HttpOnly` refresh cookies (`SameSite=lax`, `path=/api/v1/auth`) rotated on `/api/v1/auth/refresh` and revoked on `/api/v1/auth/logout` and password change.
- **Workspace Isolation**: All `/api/v1/experiments*`, `/api/v1/datasets*`, `/api/v1/projects*`, `/api/v1/api-keys*`, and `/api/v1/usage*` endpoints enforce `auth.workspace_id` ownership server-side.
- **API Keys**: `tb_live_...` keys are stored as SHA-256 hashes, shown once at creation, and enforce per-endpoint scopes.
- **CSV & Path Safety**: CSV exports sanitize formula-leading characters (`=`, `+`, `-`, `@`, `\t`, `\r`).

## Remaining Limitations
- No external penetration test has been performed.
- Email verification and team-invitation workflows are not implemented in this phase.
- SQLite is single-node; high-concurrency multi-instance deployments would require PostgreSQL.
