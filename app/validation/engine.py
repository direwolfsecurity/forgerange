#/ app/validation/engine.py

from datetime import datetime, UTC
from typing import Dict, Any


def validate_experience(authoring_state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Read-side validation engine for ForgeRange experiences.

    This function:
    - inspects authoring state
    - computes validation truth
    - NEVER mutates input
    - NEVER performs I/O
    """

    blocking = []
    warnings = []

    # ------------------------------------------------------------------
    # Blocking rules (authoring invariants)
    # ------------------------------------------------------------------

    # --- Framework validation ---
    if not authoring_state.get("frameworks"):
        blocking.append({
            "level": "BLOCK",
            "facet": "frameworks",
            "title": "No interpretive framework bound",
            "reason": "This experience currently has no framework associated with it.",
            "implication": "Observed evidence cannot be interpreted or compared across runs.",
            "required_action": "Bind at least one framework to the experience.",
        })

    # --- Dimension validation ---
    if not authoring_state.get("dimensions"):
        blocking.append({
            "level": "BLOCK",
            "facet": "dimensions",
            "title": "No measurable dimensions declared",
            "reason": "The experience declares no observable dimensions.",
            "implication": "The system cannot determine what aspects of behavior are being measured.",
            "required_action": "Declare at least one measurable dimension.",
        })

    # --- Anchor validation ---
    if authoring_state.get("dimensions") and not authoring_state.get("anchors"):
        blocking.append({
            "level": "BLOCK",
            "facet": "anchors",
            "title": "No anchors bound to declared dimensions",
            "reason": "Dimensions require at least one anchor to be observable.",
            "implication": "The experience cannot be measured without anchor points.",
            "required_action": "Bind one or more anchors to each declared dimension.",
        })

    # --- Sensor validation ---
    # Sensors are only meaningful once anchors exist

    dimensions = authoring_state.get("dimensions") or []
    anchors = authoring_state.get("anchors") or []
    sensors = authoring_state.get("sensors") or []

    declared_dimension_keys = {
        d["key"] if isinstance(d, dict) else d
        for d in dimensions
    }

    supported_dimension_keys = {
        s["dimension_key"]
        for s in sensors
        if isinstance(s, dict) and "dimension_key" in s
    }

    if dimensions and anchors:
        if not sensors:
            # CASE_04: Anchors exist, but no sensors at all
            blocking.append({
                "level": "BLOCK",
                "facet": "sensors",
                "title": "No sensors bound to declared anchors",
                "reason": "Declared anchors require sensors to produce observable signals.",
                "implication": "The experience cannot be measured or operated without sensors.",
                "required_action": "Bind one or more sensors to each declared anchor.",
            })

        elif supported_dimension_keys and (declared_dimension_keys - supported_dimension_keys):
            # CASE: Sensors exist but do not cover all dimensions
            blocking.append({
                "level": "BLOCK",
                "facet": "sensors",
                "title": "Missing sensor support for declared dimensions",
                "reason": "One or more declared dimensions have no supporting sensor.",
                "implication": "The experience cannot generate observable evidence.",
                "required_action": "Bind at least one sensor to each declared dimension.",
            })


    # --- Target validation (publishability boundary) ---
    if authoring_state.get("constraints") and not authoring_state.get("targets"):
        blocking.append({
            "level": "BLOCK",
            "facet": "targets",
            "title": "No targets declared for experience",
            "reason": "Constraints define scope but require concrete targets to apply to.",
            "implication": "The experience cannot be published without targets.",
            "required_action": "Declare one or more targets for this experience.",
        })
    # --- Reset / persistence validation (operational boundary) ---
    if authoring_state.get("targets") and not authoring_state.get("reset_policy"):
        blocking.append({
            "level": "BLOCK",
            "facet": "reset_policy",
            "title": "No reset policy defined for operational experience",
            "reason": "Operational experiences must define how state is reset or persisted between runs.",
            "implication": "Running this experience may contaminate results or infrastructure state.",
            "required_action": "Define a reset or persistence policy for this experience.",
        })


    # ------------------------------------------------------------------
    # Warnings (non-blocking quality signals)
    # ------------------------------------------------------------------

    # --- Constraints warning ---
    if not authoring_state.get("constraints"):
        warnings.append({
            "level": "WARN",
            "facet": "constraints",
            "title": "No constraints declared",
            "reason": "The experience declares no environmental or instructional constraints.",
            "implication": "Interpretation may assume ideal or unconstrained conditions.",
        })

    # ------------------------------------------------------------------
    # Lifecycle gates
    # ------------------------------------------------------------------

    # Facets that block *measurability*
    MEASURABILITY_BLOCKERS = {
        "frameworks",
        "dimensions",
        "anchors",
        "sensors",
    }
    PUBLISHABILITY_BLOCKERS = {
    "targets",
    }

    OPERATIONAL_BLOCKERS = {
        "reset_policy",
    }

    can_enter_measurable = not any(
        b["facet"] in MEASURABILITY_BLOCKERS
        for b in blocking
    )

    can_enter_publishable = (
        can_enter_measurable
        and not any(
            b["facet"] in PUBLISHABILITY_BLOCKERS
            for b in blocking
        )
        and len(warnings) == 0
    )

    # Operational readiness will be defined later (CASE 07+)
    can_enter_operational = (
        can_enter_publishable
        and not any(
            b["facet"] in OPERATIONAL_BLOCKERS
            for b in blocking
        )
    )


    return {
        "can_enter": {
            "measurable": can_enter_measurable,
            "publishable": can_enter_publishable,
            "operational": can_enter_operational,
        },
        "blocking": blocking,
        "warnings": warnings,
        "facet_status": _compute_facet_status(blocking, warnings, authoring_state),
        "computed_at": datetime.now(UTC).isoformat(),
    }


def _compute_facet_status(blocking, warnings, authoring_state):
    """
    Compute facet color map.
    This is deliberately simple for now.
    """

    facets = [
        "frameworks",
        "capabilities",
        "dimensions",
        "anchors",
        "sensors",
        "constraints",
        "targets",
        "cves",
    ]

    status = {facet: "gray" for facet in facets}

    for b in blocking:
        status[b["facet"]] = "red"

    for w in warnings:
        if status[w["facet"]] != "red":
            status[w["facet"]] = "yellow"

    # Mark explicitly present facets as green if not blocked
    for facet in facets:
        if authoring_state.get(facet) and status[facet] == "gray":
            status[facet] = "green"

    return status
