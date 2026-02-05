# app/routes/read/experience_validation.py

from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from uuid import UUID
from collections import defaultdict

# from app.tests.conftest import db
def compute_sensor_target_compatibility(db: Session, experience_id: UUID) -> dict:
    """
    Pure read-side compatibility evaluator.

    Determines whether declared Targets can satisfy
    required Sensors for an Experience.

    - NO side effects
    - NO mutation
    - Explainable output only
    """

    # ------------------------------------------------------------
    # Load required sensors (per experience)
    # ------------------------------------------------------------
    sensors = db.execute(
        text("""
            SELECT DISTINCT
                s.id AS sensor_id,
                s.key AS sensor_key,
                s.type AS sensor_type
            FROM forgerange.experience_required_sensors ers
            JOIN forgerange.sensors s
              ON s.id = ers.sensor_id
            WHERE ers.experience_id = :eid
        """),
        {"eid": experience_id},
    ).mappings().all()

    if not sensors:
        return {"sensors": []}

    # ------------------------------------------------------------
    # Load candidate targets (active only)
    # ------------------------------------------------------------
    targets = db.execute(
        text("""
            SELECT id, name, target_type
            FROM forgerange.targets
            WHERE is_active = true
        """)
    ).mappings().all()

    # ------------------------------------------------------------
    # Load target services
    # ------------------------------------------------------------
    services = db.execute(
        text("""
            SELECT
                ts.target_id,
                svc.protocol
            FROM forgerange.target_services ts
            JOIN forgerange.services svc
              ON svc.id = ts.service_id
        """)
    ).mappings().all()

    services_by_target = defaultdict(set)
    for row in services:
        services_by_target[row["target_id"]].add(row["protocol"])

    # ------------------------------------------------------------
    # Load target instances for runtime realizability
    # ------------------------------------------------------------
    instances = db.execute(
        text("""
            SELECT
                target_id,
                COUNT(*) AS instance_count
            FROM forgerange.target_instances
            WHERE experience_id = :eid
            GROUP BY target_id
        """),
        {"eid": experience_id},
    ).mappings().all()

    instance_count_by_target = {
        row["target_id"]: row["instance_count"]
        for row in instances
    }

    # ------------------------------------------------------------
    # Compatibility evaluation
    # ------------------------------------------------------------
    result = {"sensors": []}

    for s in sensors:
        sensor_entry = {
            "sensor_id": str(s["sensor_id"]),
            "sensor_key": s["sensor_key"],
            "sensor_type": s["sensor_type"],
            "targets": [],
            "has_any_compatible_target": False,
        }

        for t in targets:
            target_id = t["id"]
            target_type = t["target_type"]
            exposed_protocols = services_by_target.get(target_id, set())

            status = "compatible"
            failed_layer = None
            reason = "Compatible"

            # ----------------------------
            # Layer A — Interface
            # ----------------------------
            if s["sensor_type"] == "network" and not exposed_protocols:
                status = "incompatible"
                failed_layer = "interface"
                reason = "Sensor requires network services; target exposes none."

            elif s["sensor_type"] == "host" and target_type not in {"vm", "container"}:
                status = "incompatible"
                failed_layer = "interface"
                reason = "Host-level sensor requires VM or container target."

            elif s["sensor_type"] == "physical" and target_type not in {"ics", "physical"}:
                status = "incompatible"
                failed_layer = "interface"
                reason = "Physical sensor requires ICS or physical target."

            # ----------------------------
            # Layer C — Runtime realizability
            # ----------------------------
            if status == "compatible":
                if instance_count_by_target.get(target_id, 0) == 0:
                    status = "incompatible"
                    failed_layer = "runtime"
                    reason = "Target is not instantiated for this experience."

            if status == "compatible":
                sensor_entry["has_any_compatible_target"] = True

            sensor_entry["targets"].append({
                "target_id": str(target_id),
                "target_name": t["name"],
                "status": status,
                "failed_layer": failed_layer,
                "reason": reason,
            })

        result["sensors"].append(sensor_entry)

    return result


def validate_experience(db: Session, experience_id: str) -> dict:
    """
    Read-side validation engine for ForgeRange V2.

    This engine:
    - inspects persisted authoring state
    - computes lifecycle eligibility
    - NEVER mutates state
    - NEVER performs side effects
    """

    blocking = []
    warnings = []
    facet_status = {}
    # ------------------------------------------------
    # Load Experience (for metadata-based facets)
    # ------------------------------------------------
    exp = db.execute(
        text("""
            SELECT metadata_json
            FROM forgerange.experiences
            WHERE id = :eid
        """),
    {"eid": experience_id},
    ).mappings().one_or_none()

    # ------------------------------------------------
    # Declare canonical facets (always present)
    # ------------------------------------------------
    facet_status["anchors"] = "red"

    # ============================================================
    # FACET VALIDATION
    # ============================================================

    # -----------------------------
    # Frameworks (BLOCK)
    # -----------------------------
    framework_ok = db.execute(
        text("""
            SELECT COUNT(*) > 0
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
    # Sensors (BLOCK — Operational only)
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
    # Targets ↔ Sensors Compatibility (BLOCK — Publishable)
    # -----------------------------
    compatibility = compute_sensor_target_compatibility(db, experience_id)

    for sensor in compatibility.get("sensors", []):
        if not sensor["has_any_compatible_target"]:
            blocking.append({
                "facet": "targets",
                "sensor_id": sensor["sensor_id"],
                "reason": "No compatible targets available for required sensor",
            })
            facet_status["targets"] = "red"
        else:
            facet_status.setdefault("targets", "green")


    # -----------------------------
    # Anchor rules (BLOCK)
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
    # Constraints facet (WARN)
    # -----------------------------
    constraints = []

    if exp and isinstance(exp.get("metadata_json"), dict):
        constraints = exp["metadata_json"].get("constraints", [])

    if not constraints:
        warnings.append({
            "facet": "constraints",
            "reason": "No constraints declared (open-ended experience)"
        })
        facet_status["constraints"] = "yellow"
    else:
        facet_status["constraints"] = "green"



    # ============================================================
    # LIFECYCLE GATES — CANONICAL (V2 LOCKED)
    # ============================================================

    blocking_facets = {b["facet"] for b in blocking}

    # Draft → Measurable
    # Requires interpretability only
    MEASURABLE_BLOCKERS = {
        "frameworks",
    }

    # Measurable → Publishable
    # Requires defensible measurement
    PUBLISHABLE_BLOCKERS = {
        "frameworks",
        "dimensions",
        "anchors",
        "targets",   # targets land next
    }

    # Publishable → Operational
    # Requires runtime safety
    OPERATIONAL_BLOCKERS = {
        *PUBLISHABLE_BLOCKERS,
        "sensors",
        "reset_policy",  # future
    }
    # NOTE:
    # Measurable means "interpretable", not "complete".
    # Frameworks are the only hard gate at this stage (see lifecycle contract).

    can_enter_measurable = not (blocking_facets & MEASURABLE_BLOCKERS)

    can_enter_publishable = (
        can_enter_measurable
        and not (blocking_facets & PUBLISHABLE_BLOCKERS)
        and len(warnings) == 0
    )

    can_enter_operational = (
        can_enter_publishable
        and not (blocking_facets & OPERATIONAL_BLOCKERS)
    )

    # ============================================================
    # RESULT
    # ============================================================

    return {
        "experience_id": experience_id,
        "can_enter": {
            "measurable": can_enter_measurable,
            "publishable": can_enter_publishable,
            "operational": can_enter_operational,
        },
        "blocking": blocking,
        "warnings": warnings,
        "facet_status": facet_status,
        "compatibility": compatibility,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }

