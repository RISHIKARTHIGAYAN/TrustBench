# TrustBench Backup & Restore Guide

## Online SQLite Backup
Use `ExperimentStore.backup_database(dest_path)` (which uses Python's `sqlite3.Connection.backup()` API) to create a consistent snapshot without stopping the backend:

```powershell
cd trustbench\backend
.\.venv\Scripts\python.exe -c "from app.core.db import ExperimentStore; ExperimentStore('trustbench_experiments.db').backup_database('backups/trustbench_backup.db')"
```

## Restore Procedure
1. Stop the TrustBench backend on port `8001`.
2. Copy the current `trustbench_experiments.db` to a safe `.bak` file.
3. Replace `trustbench_experiments.db` with the verified backup file.
4. Restart the TrustBench backend and verify `/health`.
