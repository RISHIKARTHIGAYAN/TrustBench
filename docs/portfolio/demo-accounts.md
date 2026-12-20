# TrustBench Local Demo Accounts (Development Only)

Provisioned in `ws_demo_trustbench` (`TrustBench Demo Workspace`) via:
```powershell
cd trustbench\backend
.\.venv\Scripts\python.exe scripts\seed_demo_accounts.py
```

| Role | Email | Temporary Password |
|---|---|---|
| `admin` | `admin@trustbench.com` | `admintest1` |
| `evaluator` | `evaluator@trustbench.com` | `evaluatortest1` |
| `viewer` | `viewer@trustbench.com` | `viewertest1` |

> **Note**: These credentials are for local development/portfolio demonstration only. The provisioning script refuses to run when `APP_ENV=production`.
