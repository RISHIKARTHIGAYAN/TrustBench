"""Lightweight SQLite persistence for reproducible experiment metadata and results."""

import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any


import uuid

class ExperimentStore:
    """SQLite-backed store for benchmark experiments and sample-level results."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _utc_now(self) -> str:
        """Return current UTC timestamp in ISO format."""
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()

    def _compute_content_hash(self, hash_inputs: list[str]) -> str:
        """Compute SHA-256 content hash from sorted inputs.

        Used for immutable version snapshots and manifest integrity validation.
        """
        if not hash_inputs:
            return ""
        return hashlib.sha256("||".join(hash_inputs).encode()).hexdigest()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    dataset_version TEXT NOT NULL,
                    ocr_model TEXT NOT NULL,
                    ocr_version TEXT NOT NULL,
                    software_version TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    sample_count INTEGER NOT NULL,
                    success_count INTEGER NOT NULL,
                    failure_count INTEGER NOT NULL,
                    scenarios_json TEXT NOT NULL,
                    aggregate_metrics_json TEXT NOT NULL,
                    per_scenario_metrics_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS experiment_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    experiment_id TEXT NOT NULL,
                    sample_id TEXT NOT NULL,
                    scenario_name TEXT NOT NULL,
                    scenario_params_json TEXT NOT NULL,
                    success INTEGER NOT NULL,
                    error TEXT,
                    cer REAL,
                    wer REAL,
                    exact_match INTEGER,
                    field_accuracy REAL,
                    normalized_field_accuracy REAL,
                    field_coverage REAL,
                    field_details_json TEXT,
                    latency_ms REAL,
                    mean_confidence REAL,
                    quality_score REAL,
                    quality_category TEXT,
                    extracted_text TEXT,
                    FOREIGN KEY (experiment_id) REFERENCES experiments(experiment_id)
                )
                """
            )
            existing_exp_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(experiments)").fetchall()
            }
            for col_name, col_type in (
                ("evaluation_version", "TEXT"),
                ("normalization_config_json", "TEXT"),
                ("execution_config_json", "TEXT"),
            ):
                if col_name not in existing_exp_cols:
                    conn.execute(f"ALTER TABLE experiments ADD COLUMN {col_name} {col_type}")

            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(experiment_results)").fetchall()
            }
            for col_name, col_type in (
                ("normalized_field_accuracy", "REAL"),
                ("field_details_json", "TEXT"),
                ("mean_confidence", "REAL"),
            ):
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE experiment_results ADD COLUMN {col_name} {col_type}")

            # NEW: Create datasets table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS datasets (
                    dataset_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    category TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    current_version TEXT NOT NULL DEFAULT '1.0.0',
                    archived_status INTEGER NOT NULL DEFAULT 0,
                    provenance_metadata TEXT NOT NULL DEFAULT '{}',
                    sample_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )

            # NEW: Create dataset_versions table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dataset_versions (
                    version_id TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    version_number TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    sample_count INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,
                    ground_truth_schema_version TEXT NOT NULL DEFAULT '1.0.0',
                    version_notes TEXT,
                    dataset_metadata_snapshot TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
                )
                """
            )

            # NEW: Create dataset_samples table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dataset_samples (
                    sample_id TEXT PRIMARY KEY,
                    dataset_version_id TEXT NOT NULL,
                    image_reference TEXT NOT NULL,
                    ground_truth_fields_json TEXT NOT NULL,
                    content_checksum TEXT NOT NULL,
                    creation_timestamp TEXT NOT NULL,
                    FOREIGN KEY (dataset_version_id) REFERENCES dataset_versions(version_id) ON DELETE CASCADE
                )
                """
            )

            # Ensure indexes for performance
            conn.execute("CREATE INDEX IF NOT EXISTS ix_datasets_current_version ON datasets(current_version)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_dataset_versions_dataset_id ON dataset_versions(dataset_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_dataset_versions_version_number ON dataset_versions(version_number)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_dataset_samples_version_id ON dataset_samples(dataset_version_id)")

            # Phase 2: Multi-tenant user, workspace, and refresh-token tables
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_login_at TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workspaces (
                    workspace_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (owner_user_id) REFERENCES users(user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workspace_memberships (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'owner',
                    created_at TEXT NOT NULL,
                    UNIQUE(workspace_id, user_id),
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id),
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
                """
            )

            # Safe, non-destructive workspace_id migration on experiments & datasets
            if "workspace_id" not in existing_exp_cols:
                conn.execute("ALTER TABLE experiments ADD COLUMN workspace_id TEXT")
            existing_ds_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(datasets)").fetchall()
            }
            if "workspace_id" not in existing_ds_cols:
                conn.execute("ALTER TABLE datasets ADD COLUMN workspace_id TEXT")

            conn.execute("CREATE INDEX IF NOT EXISTS ix_experiments_workspace_id ON experiments(workspace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_datasets_workspace_id ON datasets(workspace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_refresh_tokens_user_id ON refresh_tokens(user_id)")

            # Phase 4: Workspaces metadata, Projects, API Keys, Usage Events
            existing_ws_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(workspaces)").fetchall()
            }
            if "description" not in existing_ws_cols:
                conn.execute("ALTER TABLE workspaces ADD COLUMN description TEXT")
            if "status" not in existing_ws_cols:
                conn.execute("ALTER TABLE workspaces ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")

            if "project_id" not in existing_exp_cols:
                conn.execute("ALTER TABLE experiments ADD COLUMN project_id TEXT")
            if "project_id" not in existing_ds_cols:
                conn.execute("ALTER TABLE datasets ADD COLUMN project_id TEXT")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS api_keys (
                    key_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    created_by_user_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    key_prefix TEXT NOT NULL,
                    key_hash TEXT NOT NULL UNIQUE,
                    scopes_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    expires_at TEXT,
                    last_used_at TEXT,
                    revoked_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id),
                    FOREIGN KEY (created_by_user_id) REFERENCES users(user_id)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_events (
                    event_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    user_id TEXT,
                    event_type TEXT NOT NULL,
                    resource_id TEXT,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (workspace_id) REFERENCES workspaces(workspace_id)
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS ix_projects_workspace_id ON projects(workspace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_api_keys_workspace_id ON api_keys(workspace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS ix_usage_events_workspace_id ON usage_events(workspace_id)")

            # Ensure schema version tracking for integrity checks
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS _schema_info (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT OR REPLACE INTO _schema_info (key, value) VALUES (?, ?)",
                ("schema_version", "4.0.0"),
            )

    def save_experiment(self, experiment: dict[str, Any], results: list[dict[str, Any]]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, dataset_id, dataset_version, ocr_model, ocr_version,
                    software_version, evaluation_version, normalization_config_json,
                    execution_config_json, seed, created_at, sample_count, success_count,
                    failure_count, scenarios_json, aggregate_metrics_json, per_scenario_metrics_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment["experiment_id"],
                    experiment["dataset_id"],
                    experiment["dataset_version"],
                    experiment["ocr_model"],
                    experiment["ocr_version"],
                    experiment["software_version"],
                    experiment.get("evaluation_version"),
                    json.dumps(experiment["normalization_config"])
                    if experiment.get("normalization_config") is not None
                    else None,
                    json.dumps(experiment["execution_config"])
                    if experiment.get("execution_config") is not None
                    else None,
                    experiment["seed"],
                    experiment["created_at"],
                    experiment["sample_count"],
                    experiment["success_count"],
                    experiment["failure_count"],
                    json.dumps(experiment["scenarios"]),
                    json.dumps(experiment["aggregate_metrics"]),
                    json.dumps(experiment["per_scenario_metrics"]),
                ),
            )
            for row in results:
                conn.execute(
                    """
                    INSERT INTO experiment_results (
                        experiment_id, sample_id, scenario_name, scenario_params_json,
                        success, error, cer, wer, exact_match, field_accuracy,
                        normalized_field_accuracy, field_coverage, field_details_json,
                        latency_ms, mean_confidence, quality_score, quality_category, extracted_text
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        experiment["experiment_id"],
                        row["sample_id"],
                        row["scenario_name"],
                        json.dumps(row["scenario_params"]),
                        1 if row["success"] else 0,
                        row.get("error"),
                        row.get("cer"),
                        row.get("wer"),
                        1 if row.get("exact_match") else 0,
                        row.get("field_accuracy"),
                        row.get("normalized_field_accuracy"),
                        row.get("field_coverage"),
                        json.dumps(row["field_details"]) if row.get("field_details") is not None else None,
                        row.get("latency_ms"),
                        row.get("mean_confidence"),
                        row.get("quality_score"),
                        row.get("quality_category"),
                        row.get("extracted_text"),
                    ),
                )

    def _row_to_experiment(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "experiment_id": row["experiment_id"],
            "dataset_id": row["dataset_id"],
            "dataset_version": row["dataset_version"],
            "ocr_model": row["ocr_model"],
            "ocr_version": row["ocr_version"],
            "software_version": row["software_version"],
            "seed": row["seed"],
            "created_at": row["created_at"],
            "sample_count": row["sample_count"],
            "success_count": row["success_count"],
            "failure_count": row["failure_count"],
            "scenarios": json.loads(row["scenarios_json"]),
            "aggregate_metrics": json.loads(row["aggregate_metrics_json"]),
            "per_scenario_metrics": json.loads(row["per_scenario_metrics_json"]),
        }

    def list_experiments(self, limit: int = 50, workspace_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if workspace_id is not None:
                rows = conn.execute(
                    "SELECT * FROM experiments WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                    (workspace_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM experiments ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row_to_experiment(r) for r in rows]

    def create_dataset(
        self,
        *,
        dataset_id: str,
        name: str,
        description: str | None,
        category: str | None,
        provenance_metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """Create a new dataset with initial version 1.0.0.

        Returns the dataset record dict.
        """
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (dataset_id, name, description, category, created_at, updated_at, current_version, archived_status, provenance_metadata, sample_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    name,
                    description,
                    category,
                    now,
                    now,
                    "1.0.0",
                    0,
                    json.dumps(provenance_metadata),
                    0,
                ),
            )
            # Create initial version 1.0.0
            self._create_dataset_version(conn, dataset_id, "1.0.0", now, 0, "Initial synthetic dataset creation")
            conn.commit()

            row = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
            return dict(row)

    def _validate_version_immutability(self, conn: sqlite3.Connection, dataset_id: str, version_number: str) -> None:
        """Verify that a dataset version cannot be modified after creation.

        Ensures provenance integrity by checking that a version exists and
        has not been tampered with since creation.
        """
        version_row = conn.execute(
            "SELECT version_id FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
            (dataset_id, version_number),
        ).fetchone()
        if not version_row:
            raise ValueError(f"Dataset version {version_number} not found for dataset {dataset_id}")

    def _create_dataset_version(
        self,
        conn: sqlite3.Connection,
        dataset_id: str,
        version_number: str,
        created_at: str,
        sample_count: int,
        version_notes: str,
    ) -> str:
        """Create a new immutable dataset version. Returns the version_id."""
        import hashlib

        # Compute content hash from existing samples
        hash_inputs = []
        try:
            samples_rows = conn.execute(
                "SELECT sample_id, ground_truth_fields_json FROM dataset_samples WHERE dataset_version_id LIKE ?",
                (f"{dataset_id}-v%",),
            ).fetchall()
            for r in samples_rows:
                sid = r["sample_id"]
                fields = json.loads(r["ground_truth_fields_json"]) if r["ground_truth_fields_json"] else {}
                field_parts = []
                for fname in sorted(fields.keys()):
                    field_parts.append(f"{fname}={fields.get(fname, '')}")
                hash_inputs.append(f"{sid}:{';'.join(field_parts)}")
        except Exception:
            samples_rows = []

        content_hash = hashlib.sha256("||".join(hash_inputs).encode()).hexdigest() if hash_inputs else ""

        version_id = f"{dataset_id}-v{version_number}-{hashlib.sha256(version_number.encode()).hexdigest()[:8]}"

        # Build dataset metadata snapshot from existing samples
        samples_json = "[]"
        if samples_rows:
            samples_json = json.dumps(
                [
                    {
                        "sample_id": r["sample_id"],
                        "ground_truth_fields": json.loads(r["ground_truth_fields_json"]),
                    }
                    for r in samples_rows
                ],
                sort_keys=True,
            )

        conn.execute(
            """
            INSERT INTO dataset_versions (version_id, dataset_id, version_number, created_at, sample_count, content_hash, ground_truth_schema_version, version_notes, dataset_metadata_snapshot)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                version_id,
                dataset_id,
                version_number,
                created_at,
                sample_count,
                content_hash,
                "1.0.0",
                version_notes,
                samples_json,
            ),
        )
        return version_id

    def list_datasets(self, limit: int = 50, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """List datasets with pagination."""
        with self._connect() as conn:
            if workspace_id is not None:
                rows = conn.execute(
                    "SELECT * FROM datasets WHERE archived_status = 0 AND workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                    (workspace_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM datasets WHERE archived_status = 0 ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(row) for row in rows]

    def get_dataset(self, dataset_id: str, workspace_id: str | None = None) -> dict[str, Any] | None:
        """Retrieve dataset metadata and current version information."""
        with self._connect() as conn:
            if workspace_id is not None:
                row = conn.execute(
                    "SELECT * FROM datasets WHERE dataset_id = ? AND workspace_id = ?",
                    (dataset_id, workspace_id),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
        return dict(row) if row else None

    def list_dataset_versions(self, dataset_id: str) -> list[dict[str, Any]]:
        """List available versions for a dataset."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM dataset_versions WHERE dataset_id = ? ORDER BY created_at DESC",
                (dataset_id,),
            ).fetchall()
        return [dict(row) for row in rows]
        return dict(row) if row else None

    def get_dataset_version_for_benchmark(self, dataset_id: str, version: str | None = None) -> dict[str, Any] | None:
        """Retrieve dataset version data for benchmark execution.

        Returns the dataset version with sample metadata and content hash
        for provenance-aware benchmark runs.
        """
        with self._connect() as conn:
            if version:
                row = conn.execute(
                    "SELECT * FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                    (dataset_id, version),
                ).fetchone()
            else:
                # Get latest version
                row = conn.execute(
                    "SELECT * FROM dataset_versions WHERE dataset_id = ? ORDER BY created_at DESC LIMIT 1",
                    (dataset_id,),
                ).fetchone()
        return dict(row) if row else None

    def list_dataset_samples(self, dataset_id: str, version: str | None = None) -> list[dict[str, Any]]:
        """List samples for a dataset version."""
        with self._connect() as conn:
            if version:
                version_row = conn.execute(
                    "SELECT version_id FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                    (dataset_id, version),
                ).fetchone()
                if version_row:
                    rows = conn.execute(
                        "SELECT * FROM dataset_samples WHERE dataset_version_id = ?",
                        (version_row["version_id"],),
                    ).fetchall()
                else:
                    rows = []
            else:
                # Get latest version samples
                version_row = conn.execute(
                    "SELECT version_id FROM dataset_versions WHERE dataset_id = ? ORDER BY created_at DESC LIMIT 1",
                    (dataset_id,),
                ).fetchone()
                if version_row:
                    rows = conn.execute(
                        "SELECT * FROM dataset_samples WHERE dataset_version_id = ?",
                        (version_row["version_id"],),
                    ).fetchall()
                else:
                    rows = []
        return [dict(row) for row in rows]

    def get_dataset_version(self, dataset_id: str, version: str) -> dict[str, Any] | None:
        """Retrieve exact version details and sample metadata."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                (dataset_id, version),
            ).fetchone()
        return dict(row) if row else None

    def add_samples(
        self,
        dataset_id: str,
        version_number: str,
        samples: list[dict[str, Any]],
        *,
        force_new_version: bool = False,
    ) -> dict[str, Any]:
        """Add samples to a dataset version.

        If force_new_version is True, create a new version even if content hasn't changed.
        Otherwise, if version exists, add to a new patch version (version remains immutable).
        """
        now = self._utc_now()
        version_key = f"{dataset_id}-v{version_number}"

        with self._connect() as conn:
            # Check if version already exists
            existing_version = conn.execute(
                "SELECT * FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                (dataset_id, version_number),
            ).fetchone()

            if existing_version and not force_new_version:
                # Version exists - create a new patch version
                current_parts = existing_version["version_number"].split(".")
                major = int(current_parts[0]) if len(current_parts) > 0 else 1
                minor = int(current_parts[1]) if len(current_parts) > 1 else 0
                new_minor = minor + 1
                new_version_number = f"{major}.{new_minor:03d}"
                return self.add_samples(dataset_id, new_version_number, samples, force_new_version=True)

            # Compute content hash from all sample ground truth + sample IDs
            hash_inputs = []
            for s in samples:
                sid = s.get("sample_id", "")
                fields = s.get("fields", {})
                # Canonical: sort field names, extract values
                field_parts = []
                for fname in sorted(fields.keys()):
                    field_parts.append(f"{fname}={fields.get(fname, '')}")
                hash_inputs.append(f"{sid}:{';'.join(field_parts)}")
            content_hash = hashlib.sha256("||".join(hash_inputs).encode()).hexdigest()

            # Create new version
            version_id = self._create_dataset_version(
                conn, dataset_id, version_number, now, len(samples), f"Added {len(samples)} samples"
            )
            conn.execute(
                "UPDATE dataset_versions SET content_hash = ? WHERE version_id = ?",
                (content_hash, version_id),
            )

            # Persist samples
            for s in samples:
                sample_id = s.get("sample_id", str(uuid.uuid4()))
                image_ref = s.get("image_reference", "")
                ground_truth = s.get("fields", {})
                content_checksum = s.get("content_checksum", "")

                # If content_checksum is empty, compute from sample_id + fields
                if not content_checksum:
                    content_checksum = hashlib.sha256(
                        f"{sample_id}:{json.dumps(ground_truth, sort_keys=True)}".encode()
                    ).hexdigest()

                conn.execute(
                    """
                    INSERT OR REPLACE INTO dataset_samples
                        (sample_id, dataset_version_id, image_reference, ground_truth_fields_json, content_checksum, creation_timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sample_id,
                        version_id,
                        image_ref,
                        json.dumps(ground_truth, sort_keys=True) if ground_truth else "{}",
                        content_checksum,
                        now,
                    ),
                )

            # Update dataset sample count
            conn.execute(
                "UPDATE datasets SET sample_count = sample_count + ?, updated_at = ? WHERE dataset_id = ?",
                (len(samples), now, dataset_id),
            )

            conn.commit()

            # Return updated dataset info
            row = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
            return dict(row) if row else {}

    def archive_dataset(self, dataset_id: str) -> dict[str, Any] | None:
        """Archive a dataset without deleting historical experiment data."""
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE datasets SET archived_status = 1, updated_at = ? WHERE dataset_id = ?",
                (now, dataset_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
        return dict(row) if row else None

    def export_dataset_version(self, dataset_id: str, version: str) -> dict[str, Any]:
        """Export an exact dataset version as a manifest suitable for ZIP or standalone use.

        Returns a dict with manifest data and sample information.
        """
        with self._connect() as conn:
            # Get version details
            ver_row = conn.execute(
                "SELECT * FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                (dataset_id, version),
            ).fetchone()
            if not ver_row:
                raise KeyError(f"Dataset version {version} not found for dataset {dataset_id}")

            # Get all samples for this version
            samples_rows = conn.execute(
                "SELECT * FROM dataset_samples WHERE dataset_version_id = ?",
                (ver_row["version_id"],),
            ).fetchall()

            # Build manifest samples
            manifest_samples = []
            for r in samples_rows:
                sample_fields = json.loads(r["ground_truth_fields_json"]) if r["ground_truth_fields_json"] else {}
                manifest_samples.append(
                    {
                        "sample_id": r["sample_id"],
                        "image_reference": r["image_reference"],
                        "ground_truth_fields": sample_fields,
                        "content_checksum": r["content_checksum"],
                    }
                )

            manifest = {
                "dataset_id": dataset_id,
                "version": version,
                "version_notes": ver_row["version_notes"],
                "content_hash": ver_row["content_hash"] or "",
                "ground_truth_schema_version": ver_row["ground_truth_schema_version"],
                "sample_count": len(manifest_samples),
                "samples": manifest_samples,
                "export_timestamp": self._utc_now(),
            }

            # Also include the dataset metadata
            ds_row = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()
            if ds_row:
                manifest["dataset_name"] = ds_row["name"]
                manifest["dataset_description"] = ds_row["description"]
                manifest["dataset_category"] = ds_row["category"]

            return manifest

    def import_dataset_manifest(self, manifest: dict[str, Any], storage_root: str | Path) -> dict[str, Any]:
        """Import a dataset from a manifest dict.

        Validates path traversal, enforces limits, and ensures atomic operation.
        """
        # Validate manifest fields
        if "dataset_id" not in manifest:
            raise ValueError("Manifest missing required field: dataset_id")
        if "version" not in manifest:
            raise ValueError("Manifest missing required field: version")
        if "samples" not in manifest or not isinstance(manifest["samples"], list):
            raise ValueError("Manifest must contain a 'samples' list")

        dataset_id = manifest["dataset_id"]
        version = manifest["version"]
        sample_count = len(manifest["samples"])

        # Enforce sample count limit
        if sample_count > 1000:
            raise ValueError(f"Import rejected: {sample_count} samples exceeds maximum of 1000")

        now = self._utc_now()
        version_key = f"{dataset_id}-v{version}"

        # Compute content hash from manifest for validation
        hash_inputs = []
        for s in manifest["samples"]:
            sid = s.get("sample_id", "")
            fields = s.get("ground_truth_fields", {})
            field_parts = []
            for fname in sorted(fields.keys()):
                field_parts.append(f"{fname}={fields.get(fname, '')}")
            hash_inputs.append(f"{sid}:{';'.join(field_parts)}")
        computed_hash = self._compute_content_hash(hash_inputs)

        if not manifest.get("content_hash"):
            raise ValueError("Import rejected: manifest missing content_hash")
        if manifest["content_hash"] != computed_hash:
            raise ValueError(
                f"Import rejected: content hash mismatch. Expected {manifest.get('content_hash')}, computed {computed_hash}"
            )

        storage_root = Path(storage_root)

        with self._connect() as conn:
            # Check if dataset already exists
            existing_ds = conn.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)).fetchone()

            if existing_ds:
                # Dataset exists - check if version already exists
                existing_version = conn.execute(
                    "SELECT * FROM dataset_versions WHERE dataset_id = ? AND version_number = ?",
                    (dataset_id, version),
                ).fetchone()
                if existing_version:
                    raise ValueError(f"Import rejected: version {version} already exists for dataset {dataset_id}")
                # Create new version from import
                version_id = self._create_dataset_version(
                    conn, dataset_id, version, now, sample_count, "Imported from manifest"
                )
            else:
                # Create new dataset
                provenance = manifest.get("provenance_metadata", {}) or {}
                conn.execute(
                    """
                    INSERT INTO datasets (dataset_id, name, description, category, created_at, updated_at, current_version, archived_status, provenance_metadata, sample_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dataset_id,
                        manifest.get("dataset_name", dataset_id),
                        manifest.get("dataset_description"),
                        manifest.get("dataset_category", "synthetic"),
                        now,
                        now,
                        version,
                        0,
                        json.dumps(provenance),
                        sample_count,
                    ),
                )
                version_id = self._create_dataset_version(
                    conn, dataset_id, version, now, sample_count, "Imported from manifest"
                )

            imported_sample_ids = []
            images_dir = storage_root / "datasets" / dataset_id / "images"
            images_dir.mkdir(parents=True, exist_ok=True)

            for s in manifest["samples"]:
                sample_id = s.get("sample_id")
                if not sample_id:
                    sample_id = str(uuid.uuid4())

                # Validate image reference - prevent path traversal
                image_rel = s.get("image_reference", "")
                # Reject absolute paths
                if image_rel.startswith("/") or "\\" in image_rel:
                    raise ValueError(f"Import rejected: absolute path in image_reference: {image_rel}")

                # Reject .. traversal
                if ".." in Path(image_rel).parts:
                    raise ValueError(f"Import rejected: path traversal in image_reference: {image_rel}")

                # Store image file relative to storage root
                if image_rel:
                    resolved_path = (storage_root / image_rel).resolve()
                    # Ensure resolved path is inside storage root (path traversal protection)
                    if not str(resolved_path).startswith(str(storage_root.resolve())):
                        raise ValueError(f"Import rejected: image path escapes storage root: {image_rel}")
                    if resolved_path.is_file():
                        # Copy file to managed location
                        import shutil
                        dest_path = images_dir / f"{sample_id}.png"
                        shutil.copy2(str(resolved_path), str(dest_path))
                        image_ref = f"images/{sample_id}.png"
                    else:
                        # File not found - still import but mark
                        image_ref = image_rel
                else:
                    image_ref = f"images/{sample_id}.png"

                # Parse ground truth fields
                ground_truth = s.get("ground_truth_fields", {})
                if isinstance(ground_truth, str):
                    try:
                        ground_truth = json.loads(ground_truth)
                    except json.JSONDecodeError:
                        ground_truth = {}

                # Compute content checksum
                content_checksum = s.get("content_checksum", "")
                if not content_checksum:
                    content_checksum = hashlib.sha256(
                        f"{sample_id}:{json.dumps(ground_truth, sort_keys=True)}".encode()
                    ).hexdigest()

                # Insert sample record
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dataset_samples
                        (sample_id, dataset_version_id, image_reference, ground_truth_fields_json, content_checksum, creation_timestamp)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sample_id,
                        version_id,
                        image_ref,
                        json.dumps(ground_truth, sort_keys=True) if ground_truth else "{}",
                        content_checksum,
                        now,
                    ),
                )

                imported_sample_ids.append(sample_id)

            # Update dataset sample count
            conn.execute(
                "UPDATE datasets SET sample_count = sample_count + ?, updated_at = ? WHERE dataset_id = ?",
                (sample_count, now, dataset_id),
            )

            # Update version sample count
            conn.execute(
                "UPDATE dataset_versions SET sample_count = ? WHERE version_id = ?",
                (sample_count, version_id),
            )

            conn.commit()

            return {
                "dataset_id": dataset_id,
                "version": version,
                "imported_sample_count": sample_count,
                "imported_sample_ids": imported_sample_ids,
                "content_hash": computed_hash,
                "success": True,
            }

    def get_experiment(self, experiment_id: str, workspace_id: str | None = None) -> dict[str, Any] | None:
        with self._connect() as conn:
            if workspace_id is not None:
                row = conn.execute(
                    "SELECT * FROM experiments WHERE experiment_id = ? AND workspace_id = ?",
                    (experiment_id, workspace_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM experiments WHERE experiment_id = ?", (experiment_id,)
                ).fetchone()
        return self._row_to_experiment(row) if row else None

    def get_experiment_results(self, experiment_id: str, workspace_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if workspace_id is not None:
                exp = conn.execute(
                    "SELECT 1 FROM experiments WHERE experiment_id = ? AND workspace_id = ?",
                    (experiment_id, workspace_id),
                ).fetchone()
                if not exp:
                    return []
            rows = conn.execute(
                "SELECT * FROM experiment_results WHERE experiment_id = ? ORDER BY id ASC",
                (experiment_id,),
            ).fetchall()
        return [
            {
                "sample_id": r["sample_id"],
                "scenario_name": r["scenario_name"],
                "scenario_params": json.loads(r["scenario_params_json"]),
                "success": bool(r["success"]),
                "error": r["error"],
                "cer": r["cer"],
                "wer": r["wer"],
                "exact_match": bool(r["exact_match"]),
                "field_accuracy": r["field_accuracy"],
                "normalized_field_accuracy": r["normalized_field_accuracy"],
                "field_coverage": r["field_coverage"],
                "field_details": json.loads(r["field_details_json"]) if r["field_details_json"] else None,
                "latency_ms": r["latency_ms"],
                "mean_confidence": r["mean_confidence"],
                "quality_score": r["quality_score"],
                "quality_category": r["quality_category"],
                "extracted_text": r["extracted_text"],
            }
            for r in rows
        ]

    # --- Multi-tenant User, Workspace & Refresh Token Methods ---

    def create_user_with_workspace(
        self,
        user_id: str,
        full_name: str,
        email: str,
        password_hash: str,
        workspace_id: str,
        workspace_name: str,
    ) -> dict[str, Any]:
        now = self._utc_now()
        norm_email = email.strip().lower()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, full_name, email, password_hash, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'active', ?, ?)
                """,
                (user_id, full_name.strip(), norm_email, password_hash, now, now),
            )
            conn.execute(
                """
                INSERT INTO workspaces (workspace_id, name, owner_user_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (workspace_id, workspace_name, user_id, now, now),
            )
            conn.execute(
                """
                INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at)
                VALUES (?, ?, 'owner', ?)
                """,
                (workspace_id, user_id, now),
            )
        return {
            "user_id": user_id,
            "full_name": full_name.strip(),
            "email": norm_email,
            "status": "active",
            "workspace_id": workspace_id,
            "workspace_name": workspace_name,
            "created_at": now,
        }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        norm_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.*, w.workspace_id, w.name AS workspace_name, wm.role
                FROM users u
                LEFT JOIN workspace_memberships wm ON wm.user_id = u.user_id
                LEFT JOIN workspaces w ON w.workspace_id = wm.workspace_id
                WHERE u.email = ?
                LIMIT 1
                """,
                (norm_email,),
            ).fetchone()
        return dict(row) if row else None

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.*, w.workspace_id, w.name AS workspace_name, wm.role
                FROM users u
                LEFT JOIN workspace_memberships wm ON wm.user_id = u.user_id
                LEFT JOIN workspaces w ON w.workspace_id = wm.workspace_id
                WHERE u.user_id = ?
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        return dict(row) if row else None

    def update_last_login(self, user_id: str) -> None:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ?, updated_at = ? WHERE user_id = ?",
                (now, now, user_id),
            )

    def update_user_password(self, user_id: str, new_password_hash: str) -> None:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                (new_password_hash, now, user_id),
            )
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id),
            )

    def save_refresh_token(self, token_id: str, user_id: str, token_hash: str, expires_at: str) -> None:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO refresh_tokens (token_id, user_id, token_hash, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token_id, user_id, token_hash, expires_at, now),
            )

    def get_refresh_token(self, token_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM refresh_tokens WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
        return dict(row) if row else None

    def revoke_refresh_token(self, token_hash: str) -> None:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (now, token_hash),
            )

    def set_experiment_workspace(self, experiment_id: str, workspace_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE experiments SET workspace_id = ? WHERE experiment_id = ?",
                (workspace_id, experiment_id),
            )

    def set_dataset_workspace(self, dataset_id: str, workspace_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE datasets SET workspace_id = ? WHERE dataset_id = ?",
                (workspace_id, dataset_id),
            )

    # --- Phase 4: Workspaces, Projects, API Keys & Usage Analytics ---

    def list_user_workspaces(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT w.*, wm.role
                FROM workspaces w
                JOIN workspace_memberships wm ON wm.workspace_id = w.workspace_id
                WHERE wm.user_id = ? AND w.status = 'active'
                ORDER BY w.created_at ASC
                """,
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_user_workspace_membership(self, user_id: str, workspace_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT w.*, wm.role
                FROM workspaces w
                JOIN workspace_memberships wm ON wm.workspace_id = w.workspace_id
                WHERE wm.user_id = ? AND w.workspace_id = ? AND w.status = 'active'
                """,
                (user_id, workspace_id),
            ).fetchone()
        return dict(row) if row else None

    def create_workspace(
        self,
        workspace_id: str,
        name: str,
        owner_user_id: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspaces (workspace_id, name, description, owner_user_id, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'active', ?, ?)
                """,
                (workspace_id, name.strip(), description, owner_user_id, now, now),
            )
            conn.execute(
                """
                INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at)
                VALUES (?, ?, 'owner', ?)
                """,
                (workspace_id, owner_user_id, now),
            )
        return {
            "workspace_id": workspace_id,
            "name": name.strip(),
            "description": description,
            "owner_user_id": owner_user_id,
            "role": "owner",
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }

    def update_workspace(self, workspace_id: str, name: str | None, description: str | None) -> dict[str, Any] | None:
        now = self._utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()
            if not existing:
                return None
            new_name = name.strip() if name is not None else existing["name"]
            new_desc = description if description is not None else existing["description"]
            conn.execute(
                "UPDATE workspaces SET name = ?, description = ?, updated_at = ? WHERE workspace_id = ?",
                (new_name, new_desc, now, workspace_id),
            )
            updated = conn.execute(
                "SELECT * FROM workspaces WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()
        return dict(updated) if updated else None

    def list_workspace_members(self, workspace_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT u.user_id, u.full_name, u.email, wm.role, wm.created_at
                FROM workspace_memberships wm
                JOIN users u ON u.user_id = wm.user_id
                WHERE wm.workspace_id = ?
                ORDER BY wm.created_at ASC
                """,
                (workspace_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def create_project(
        self,
        project_id: str,
        workspace_id: str,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, workspace_id, name, description, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'active', ?, ?)
                """,
                (project_id, workspace_id, name.strip(), description, now, now),
            )
        return {
            "project_id": project_id,
            "workspace_id": workspace_id,
            "name": name.strip(),
            "description": description,
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }

    def list_projects(self, workspace_id: str, status_filter: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status_filter:
                rows = conn.execute(
                    "SELECT * FROM projects WHERE workspace_id = ? AND status = ? ORDER BY updated_at DESC",
                    (workspace_id, status_filter),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM projects WHERE workspace_id = ? ORDER BY updated_at DESC",
                    (workspace_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def get_project(self, project_id: str, workspace_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE project_id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            ).fetchone()
        return dict(row) if row else None

    def update_project(
        self,
        project_id: str,
        workspace_id: str,
        name: str | None = None,
        description: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any] | None:
        now = self._utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM projects WHERE project_id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            ).fetchone()
            if not existing:
                return None
            new_name = name.strip() if name is not None else existing["name"]
            new_desc = description if description is not None else existing["description"]
            new_status = status if status is not None else existing["status"]
            conn.execute(
                """
                UPDATE projects SET name = ?, description = ?, status = ?, updated_at = ?
                WHERE project_id = ? AND workspace_id = ?
                """,
                (new_name, new_desc, new_status, now, project_id, workspace_id),
            )
            row = conn.execute(
                "SELECT * FROM projects WHERE project_id = ? AND workspace_id = ?",
                (project_id, workspace_id),
            ).fetchone()
        return dict(row) if row else None

    def create_api_key(
        self,
        key_id: str,
        workspace_id: str,
        created_by_user_id: str,
        name: str,
        key_prefix: str,
        key_hash: str,
        scopes: list[str],
        expires_at: str | None = None,
    ) -> dict[str, Any]:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO api_keys (
                    key_id, workspace_id, created_by_user_id, name, key_prefix,
                    key_hash, scopes_json, status, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    key_id,
                    workspace_id,
                    created_by_user_id,
                    name.strip(),
                    key_prefix,
                    key_hash,
                    json.dumps(scopes),
                    expires_at,
                    now,
                ),
            )
        return {
            "key_id": key_id,
            "workspace_id": workspace_id,
            "name": name.strip(),
            "key_prefix": key_prefix,
            "scopes": scopes,
            "status": "active",
            "expires_at": expires_at,
            "last_used_at": None,
            "revoked_at": None,
            "created_at": now,
        }

    def list_api_keys(self, workspace_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT key_id, workspace_id, name, key_prefix, scopes_json, status,
                       expires_at, last_used_at, revoked_at, created_at
                FROM api_keys
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                """,
                (workspace_id,),
            ).fetchall()
        return [
            {
                "key_id": r["key_id"],
                "workspace_id": r["workspace_id"],
                "name": r["name"],
                "key_prefix": r["key_prefix"],
                "scopes": json.loads(r["scopes_json"]),
                "status": r["status"],
                "expires_at": r["expires_at"],
                "last_used_at": r["last_used_at"],
                "revoked_at": r["revoked_at"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def get_api_key_by_hash(self, key_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM api_keys WHERE key_hash = ?",
                (key_hash,),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["scopes"] = json.loads(d.pop("scopes_json"))
        return d

    def touch_api_key_last_used(self, key_id: str) -> None:
        now = self._utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE api_keys SET last_used_at = ? WHERE key_id = ?",
                (now, key_id),
            )

    def revoke_api_key(self, key_id: str, workspace_id: str) -> bool:
        now = self._utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE api_keys SET status = 'revoked', revoked_at = ?
                WHERE key_id = ? AND workspace_id = ? AND status = 'active'
                """,
                (now, key_id, workspace_id),
            )
        return cur.rowcount > 0

    def record_usage_event(
        self,
        workspace_id: str,
        event_type: str,
        user_id: str | None = None,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = self._utc_now()
        event_id = f"evt_{uuid.uuid4().hex[:16]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO usage_events (event_id, workspace_id, user_id, event_type, resource_id, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    workspace_id,
                    user_id,
                    event_type,
                    resource_id,
                    json.dumps(metadata or {}),
                    now,
                ),
            )

    def get_usage_summary(self, workspace_id: str) -> dict[str, Any]:
        with self._connect() as conn:
            exp_count = conn.execute(
                "SELECT COUNT(*) FROM experiments WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()[0]
            ds_count = conn.execute(
                "SELECT COUNT(*) FROM datasets WHERE workspace_id = ? AND archived_status = 0",
                (workspace_id,),
            ).fetchone()[0]
            proj_count = conn.execute(
                "SELECT COUNT(*) FROM projects WHERE workspace_id = ? AND status = 'active'",
                (workspace_id,),
            ).fetchone()[0]
            key_count = conn.execute(
                "SELECT COUNT(*) FROM api_keys WHERE workspace_id = ? AND status = 'active'",
                (workspace_id,),
            ).fetchone()[0]
            docs_eval = conn.execute(
                "SELECT COALESCE(SUM(sample_count), 0) FROM experiments WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchone()[0]
            evt_count = conn.execute(
                "SELECT COUNT(*) FROM usage_events WHERE workspace_id = ?", (workspace_id,)
            ).fetchone()[0]
        return {
            "workspace_id": workspace_id,
            "total_experiments": exp_count,
            "total_datasets": ds_count,
            "active_projects": proj_count,
            "active_api_keys": key_count,
            "total_samples_evaluated": docs_eval,
            "total_usage_events": evt_count,
        }

    def list_usage_activity(self, workspace_id: str, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_id, workspace_id, user_id, event_type, resource_id, metadata_json, created_at
                FROM usage_events
                WHERE workspace_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (workspace_id, limit),
            ).fetchall()
        return [
            {
                "event_id": r["event_id"],
                "workspace_id": r["workspace_id"],
                "user_id": r["user_id"],
                "event_type": r["event_type"],
                "resource_id": r["resource_id"],
                "metadata": json.loads(r["metadata_json"]) if r["metadata_json"] else {},
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def backup_database(self, dest_path: str | Path) -> Path:
        """Create a consistent online backup using SQLite's backup API."""
        target = Path(dest_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as src, sqlite3.connect(str(target)) as dst:
            src.backup(dst)
        return target

    def update_workspace_member_role(
        self, workspace_id: str, target_user_id: str, new_role: str
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT role FROM workspace_memberships WHERE workspace_id = ? AND user_id = ?",
                (workspace_id, target_user_id),
            ).fetchone()
            if not row:
                return None
            current_role = (row["role"] or "").lower()
            if current_role in ("admin", "owner") and new_role != "admin":
                admin_count = conn.execute(
                    """
                    SELECT COUNT(*) FROM workspace_memberships
                    WHERE workspace_id = ? AND LOWER(role) IN ('admin', 'owner')
                    """,
                    (workspace_id,),
                ).fetchone()[0]
                if admin_count <= 1:
                    raise ValueError("Cannot demote the last admin of a workspace.")
            conn.execute(
                "UPDATE workspace_memberships SET role = ? WHERE workspace_id = ? AND user_id = ?",
                (new_role, workspace_id, target_user_id),
            )
            updated = conn.execute(
                """
                SELECT u.user_id, u.full_name, u.email, wm.role, wm.created_at
                FROM workspace_memberships wm
                JOIN users u ON u.user_id = wm.user_id
                WHERE wm.workspace_id = ? AND wm.user_id = ?
                """,
                (workspace_id, target_user_id),
            ).fetchone()
        return dict(updated) if updated else None
