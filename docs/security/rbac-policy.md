# TrustBench RBAC Policy

## Roles
- **admin**: Full workspace control (datasets, benchmarks, projects, member roles, workspace settings, API keys, reports, usage).
- **evaluator**: Can create/update datasets, run benchmarks, create/update projects, view results/usage, and export reports. Cannot manage members, workspace settings, archive projects, or manage API keys.
- **viewer**: Read-only access to datasets, experiments, scenario/field analytics, reports, members, and usage.

## Enforcement
- Enforced server-side via `require_workspace_permission(permission)` in `app/core/auth.py`.
- Unauthorized operations return `403 Forbidden`; unauthenticated requests return `401 Unauthorized`.
- The last `admin` in a workspace cannot be demoted.
