#!/usr/bin/env python3
"""
ForgeRange – Step 13B Harness Assertions

Validates:
- Required Step 13B tables exist
- Seeded skills (T1046, T0842) exist and are correct
- Each skill has exactly 5 Dreyfus context requirements
- Each skill has exactly 5 skill rules
- Skill rule JSON is structurally valid
"""

from __future__ import annotations

import sys
import json
from pathlib import Path
from typing import Dict, Any

from sqlalchemy import text

# ---------------------------------------------------------------------------
# Ensure repo root is on PYTHONPATH (match assert_backend.py exactly)
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# Import app DB engine (single source of truth)
# ---------------------------------------------------------------------------
from app.db import engine  # noqa: E402

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

REQUIRED_TABLES = {
    "skills",
    "anchor_context_requirements",
    "skill_rules",
    "skill_assertions",
    "skill_progress_state",
}

DREYFUS_LEVELS = [
    "novice",
    "advanced_beginner",
    "competent",
    "proficient",
    "expert",
]

SEEDED_SKILLS = [
    ("attack.enterprise.t1046.network_service_discovery", "enterprise", "T1046"),
    ("attack.ics.t0842.network_sniffing", "ics", "T0842"),
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fetchall(conn, sql: str, params: Dict[str, Any] | None = None):
    return conn.execute(text(sql), params or {}).mappings().all()


def _fetchone(conn, sql: str, params: Dict[str, Any] | None = None):
    return conn.execute(text(sql), params or {}).mappings().one()


# ---------------------------------------------------------------------------
# Assertions
# ---------------------------------------------------------------------------

def run() -> None:
    with engine.connect() as conn:
        # 1) Required tables exist
        tables = _fetchall(
            conn,
            """
            SELECT tablename
            FROM pg_tables
            WHERE schemaname = 'forgerange';
            """,
        )
        found_tables = {r["tablename"] for r in tables}
        missing = REQUIRED_TABLES - found_tables
        assert not missing, f"❌ Missing required Step 13B tables: {missing}"

        # 2) Seeded skills exist and match expectations
        for key, domain, technique_id in SEEDED_SKILLS:
            row = _fetchone(
                conn,
                """
                SELECT key, domain, technique_id
                FROM forgerange.skills
                WHERE key = :key;
                """,
                {"key": key},
            )
            assert row["domain"] == domain, (
                f"❌ Skill {key} domain mismatch: {row['domain']} != {domain}"
            )
            assert row["technique_id"] == technique_id, (
                f"❌ Skill {key} technique_id mismatch: "
                f"{row['technique_id']} != {technique_id}"
            )

        # 3) Context requirements + rules per skill
        for key, _domain, _technique_id in SEEDED_SKILLS:
            skill = _fetchone(
                conn,
                "SELECT id FROM forgerange.skills WHERE key = :key;",
                {"key": key},
            )
            skill_id = skill["id"]

            # Context requirements: exactly 5 Dreyfus levels
            ctx_rows = _fetchall(
                conn,
                """
                SELECT dreyfus_level
                FROM forgerange.anchor_context_requirements
                WHERE skill_id = :skill_id;
                """,
                {"skill_id": skill_id},
            )
            ctx_levels = sorted({r["dreyfus_level"] for r in ctx_rows})
            assert ctx_levels == sorted(DREYFUS_LEVELS), (
                f"❌ Context requirements for {key} must cover "
                f"{DREYFUS_LEVELS}, got {ctx_levels}"
            )

            # Skill rules: exactly 5 Dreyfus levels
            rule_rows = _fetchall(
                conn,
                """
                SELECT dreyfus_level, rule_definition
                FROM forgerange.skill_rules
                WHERE skill_id = :skill_id;
                """,
                {"skill_id": skill_id},
            )
            rule_levels = sorted({r["dreyfus_level"] for r in rule_rows})
            assert rule_levels == sorted(DREYFUS_LEVELS), (
                f"❌ Skill rules for {key} must cover "
                f"{DREYFUS_LEVELS}, got {rule_levels}"
            )

            # 4) Light JSON validation of rule definitions
            for r in rule_rows:
                rd = r["rule_definition"]
                if isinstance(rd, str):
                    rd = json.loads(rd)

                if "min_distinct_target_instances" in rd:
                    v = rd["min_distinct_target_instances"]
                    assert isinstance(v, int) and v >= 1, (
                        f"❌ {key} {r['dreyfus_level']}: "
                        f"min_distinct_target_instances must be int >= 1"
                    )

                if "required_anchors" in rd:
                    v = rd["required_anchors"]
                    assert (
                        isinstance(v, list)
                        and all(isinstance(x, str) for x in v)
                    ), (
                        f"❌ {key} {r['dreyfus_level']}: "
                        f"required_anchors must be list[str]"
                    )

                if "requires_contextual_transfer" in rd:
                    v = rd["requires_contextual_transfer"]
                    assert isinstance(v, bool), (
                        f"❌ {key} {r['dreyfus_level']}: "
                        f"requires_contextual_transfer must be bool"
                    )

        print("✅ Step 13B skill schemas + seed data locked and verified")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    run()
