"""Development-only script to idempotently provision RBAC demo accounts."""

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.auth import hash_password
from app.core.config import get_settings
from app.core.db import ExperimentStore

DEMO_WORKSPACE_ID = "ws_demo_trustbench"
DEMO_WORKSPACE_NAME = "TrustBench Demo Workspace"

DEMO_ACCOUNTS = [
    ("Admin Test", "admin@trustbench.com", "admintest1", "admin"),
    ("Evaluator Test", "evaluator@trustbench.com", "evaluatortest1", "evaluator"),
    ("Viewer Test", "viewer@trustbench.com", "viewertest1", "viewer"),
]


def main() -> None:
    settings = get_settings()
    if settings.app_env.lower() == "production":
        raise RuntimeError("Demo account provisioning is forbidden in production.")

    store = ExperimentStore(settings.database_path)
    now = store._utc_now()

    with store._connect() as conn:
        for full_name, email, raw_pw, role in DEMO_ACCOUNTS:
            pw_hash = hash_password(raw_pw)
            existing = conn.execute(
                "SELECT user_id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if existing:
                user_id = existing["user_id"]
                conn.execute(
                    "UPDATE users SET full_name = ?, password_hash = ?, status = 'active', updated_at = ? WHERE user_id = ?",
                    (full_name, pw_hash, now, user_id),
                )
            else:
                user_id = f"usr_{uuid.uuid4().hex[:16]}"
                conn.execute(
                    """
                    INSERT INTO users (user_id, full_name, email, password_hash, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'active', ?, ?)
                    """,
                    (user_id, full_name, email, pw_hash, now, now),
                )

            if role == "admin":
                ws = conn.execute(
                    "SELECT workspace_id FROM workspaces WHERE workspace_id = ?",
                    (DEMO_WORKSPACE_ID,),
                ).fetchone()
                if not ws:
                    conn.execute(
                        """
                        INSERT INTO workspaces (workspace_id, name, description, owner_user_id, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, 'active', ?, ?)
                        """,
                        (DEMO_WORKSPACE_ID, DEMO_WORKSPACE_NAME, "Local RBAC demonstration workspace", user_id, now, now),
                    )

            conn.execute(
                """
                INSERT INTO workspace_memberships (workspace_id, user_id, role, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(workspace_id, user_id) DO UPDATE SET role = excluded.role
                """,
                (DEMO_WORKSPACE_ID, user_id, role, now),
            )
    print("Provisioned demo accounts in", DEMO_WORKSPACE_ID)


if __name__ == "__main__":
    main()
