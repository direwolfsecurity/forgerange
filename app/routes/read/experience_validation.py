#/app/routes/read/experience_validation.py

from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session


def validate_experience(db: Session, experience_id: str) -> dict:
    blocking = []
    warnings = []
    facet_status = {}

    # -----------------------------
    # Framework facet (BLOCK)
    # -----------------------------
    framework_ok = db.execute(
        text("""
            SELECT COUNT(*) > 0 AS ok
            FROM forgerange.experience_frameworks
            WHERE experience_id = :eid
        """),
        {"eid": experience_id},
    ).scalar()

    if not framework_ok:
        blocking.append({
            "facet": "frameworks",
            "reason": "No frameworks bound to experience",
        })
        facet_status["frameworks"] = "red"
    else:
        facet_status["frameworks"] = "green"

    # -----------------------------
    # Dimensions + Anchors (BLOCK)
    # -----------------------------
    dim_rows = db.execute(
        text("""
            SELECT
                d.dimension_key,
                COUNT(a.id) AS anchor_count
            FROM forgerange.experience_dimensions d
            LEFT JOIN forgerange.anchors a
              ON a.experience_id = d.experience_id
             AND a.dimension_key = d.dimension_key
            WHERE d.experience_id = :eid
            GROUP BY d.dimension_key
        """),
        {"eid": experience_id},
    ).mappings().all()

    if not dim_rows:
        blocking.append({
            "facet": "dimensions",
            "reason": "No dimensions declared",
        })
        facet_status["dimensions"] = "red"
    else:
        missing_anchors = [
            r["dimension_key"] for r in dim_rows if r["anchor_count"] == 0
        ]
        if missing_anchors:
            for dim in missing_anchors:
                blocking.append({
                    "facet": "anchors",
                    "dimension": dim,
                    "reason": "Dimension has no anchors",
                })
            facet_status["anchors"] = "red"
            facet_status["dimensions"] = "red"
        else:
            facet_status["anchors"] = "green"
            facet_status["dimensions"] = "green"

    # -----------------------------
    # Sensor coverage (BLOCK)
    # -----------------------------
    uncovered_dims = db.execute(
        text("""
            SELECT d.dimension_key
            FROM forgerange.experience_dimensions d
            LEFT JOIN forgerange.experience_required_sensors ers
              ON ers.experience_id = d.experience_id
             AND ers.dimension_key = d.dimension_key
            WHERE d.experience_id = :eid
            GROUP BY d.dimension_key
            HAVING COUNT(ers.sensor_id) = 0
        """),
        {"eid": experience_id},
    ).scalars().all()

    if uncovered_dims:
        for dim in uncovered_dims:
            blocking.append({
                "facet": "sensors",
                "dimension": dim,
                "reason": "No sensors declared for dimension",
            })
        facet_status["sensors"] = "red"
    else:
        facet_status["sensors"] = "green"

    # -----------------------------
    # Anchor rules present (BLOCK)
    # -----------------------------
    anchors_missing_rules = db.execute(
        text("""
            SELECT a.id
            FROM forgerange.anchors a
            LEFT JOIN forgerange.anchor_rules r
              ON r.anchor_id = a.id
            WHERE a.experience_id = :eid
              AND r.id IS NULL
        """),
        {"eid": experience_id},
    ).scalars().all()

    if anchors_missing_rules:
        for aid in anchors_missing_rules:
            blocking.append({
                "facet": "anchors",
                "anchor_id": str(aid),
                "reason": "Anchor has no rules",
            })
        facet_status["anchors"] = "red"

    # -----------------------------
    # Constraints (WARNING ONLY)
    # -----------------------------
    no_constraints = db.execute(
        text("""
            SELECT COUNT(*) = 0
            FROM forgerange.experience_mode_overlays
            WHERE experience_id = :eid
        """),
        {"eid": experience_id},
    ).scalar()

    if no_constraints:
        warnings.append({
            "facet": "constraints",
            "reason": "No constraints declared (open-ended experience)",
        })
        facet_status["constraints"] = "yellow"
    else:
        facet_status["constraints"] = "green"

    # -----------------------------
    # Lifecycle eligibility
    # -----------------------------
    can_enter_measurable = len(blocking) == 0

    can_enter_publishable = (
        can_enter_measurable
        and not any(b["facet"] == "sensors" for b in blocking)
    )

    return {
        "experience_id": experience_id,
        "can_enter": {
            "measurable": can_enter_measurable,
            "publishable": can_enter_publishable,
            "operational": False,  # runtime-gated later
        },
        "blocking": blocking,
        "warnings": warnings,
        "facet_status": facet_status,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
