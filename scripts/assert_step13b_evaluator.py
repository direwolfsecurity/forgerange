#!/usr/bin/env python3
"""
ForgeRange – Step 13B Evaluator Harness

Asserts:
- Evaluator imports cleanly
- No skill assertions without anchor awards
- Evaluator is idempotent
- Rebuild path does not explode
"""

from __future__ import annotations

import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

# ---------------------------------------------------------------------------
# Ensure repo root is on PYTHONPATH
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# Imports (must succeed)
# ---------------------------------------------------------------------------
from app.db import engine  # noqa: E402
from app.services.skill_evaluator import (  # noqa: E402
    evaluate_anchor_award,
    rebuild_participant_skills,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _scalar(conn, sql: str, params=None):
    return conn.execute(text(sql), params or {}).scalar()


def _fetchone(conn, sql: str, params=None):
    return conn.execute(text(sql), params or {}).mappings().one_or_none()


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

def run() -> None:
    with engine.connect() as conn:
        # ---------------------------------------------------------
        # 1) Pick a participant that exists
        # ---------------------------------------------------------
        participant_id = _scalar(
            conn,
            "SELECT id FROM participants LIMIT 1;"
        )

        assert participant_id, (
            "❌ No participants found. "
            "Evaluator harness requires at least one participant."
        )

        # ---------------------------------------------------------
        # 2) Baseline: no skill assertions yet
        # ---------------------------------------------------------
        baseline_count = _scalar(
            conn,
            """
            SELECT COUNT(*)
            FROM skill_assertions
            WHERE participant_id = :pid;
            """,
            {"pid": participant_id},
        )

        # ---------------------------------------------------------
        # 3) Rebuild with no anchors (must be safe)
        # ---------------------------------------------------------
        rebuild_participant_skills(participant_id)


        after_rebuild_count = _scalar(
            conn,
            """
            SELECT COUNT(*)
            FROM skill_assertions
            WHERE participant_id = :pid;
            """,
            {"pid": participant_id},
        )

        assert baseline_count == after_rebuild_count, (
            "❌ Rebuild asserted skills without anchors."
        )

        # ---------------------------------------------------------
        # 4) If anchor awards exist, evaluator must be idempotent
        # ---------------------------------------------------------
        award = _fetchone(
            conn,
            """
            SELECT id
            FROM anchor_awards
            WHERE participant_id = :pid
            LIMIT 1;
            """,
            {"pid": participant_id},
        )

        if award:
            evaluate_anchor_award(award["id"])
            count_after_first = _scalar(
                conn,
                """
                SELECT COUNT(*)
                FROM skill_assertions
                WHERE participant_id = :pid;
                """,
                {"pid": participant_id},
            )

            evaluate_anchor_award(award["id"])
            count_after_second = _scalar(
                conn,
                """
                SELECT COUNT(*)
                FROM skill_assertions
                WHERE participant_id = :pid;
                """,
                {"pid": participant_id},
            )

            assert count_after_first == count_after_second, (
                "❌ Evaluator is not idempotent."
            )

        print("✅ Step 13B evaluator harness passed")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    run()
