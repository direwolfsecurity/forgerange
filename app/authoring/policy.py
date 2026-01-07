# app/authoring/policy.py

from typing import Dict, Any


def reason(code: str, message: str) -> Dict[str, str]:
    return {"code": code, "message": message}


def compute_authoring_policy(*, experience, validation, actor) -> Dict[str, Any]:
    can_write = actor.has_capability("experience:write")

    # ----------------------------
    # Lifecycle transitions
    # ----------------------------
    transitions = {}

    def transition(name, allowed, reasons):
        transitions[name] = {
            "allowed": allowed,
            "reasons": reasons,
        }

    if not can_write:
        for t in ("measurable", "publishable", "operational"):
            transition(
                t,
                False,
                [reason("INSUFFICIENT_CAPABILITY", "You do not have permission to modify this experience.")]
            )
    else:
        # measurable
        transition(
            "measurable",
            validation.can_enter["measurable"],
            [] if validation.can_enter["measurable"] else [
                reason("BLOCKERS_PRESENT", "Resolve blocking issues before entering measurable.")
            ],
        )

        # publishable
        if validation.warnings:
            transition(
                "publishable",
                False,
                [reason("WARNINGS_PRESENT", "Resolve warnings before publishing.")]
            )
        else:
            transition(
                "publishable",
                validation.can_enter["publishable"],
                [] if validation.can_enter["publishable"] else [
                    reason("BLOCKERS_PRESENT", "Resolve blocking issues before publishing.")
                ],
            )

        # operational
        if not validation.can_enter["operational"]:
            transition(
                "operational",
                False,
                [reason("NOT_PUBLISHABLE", "Experience must be publishable before becoming operational.")]
            )
        else:
            transition("operational", True, [])

    # ----------------------------
    # Facet editor policies
    # ----------------------------
    facets = {}
    for name, status in validation.facet_status.items():
        if not can_write:
            facets[name] = {
                "status": status,
                "editor": {
                    "mode": "read",
                    "enabled": False,
                    "reasons": [
                        reason("INSUFFICIENT_CAPABILITY", "You do not have permission to edit this experience.")
                    ],
                },
            }
        elif experience.lifecycle_state == "operational":
            facets[name] = {
                "status": status,
                "editor": {
                    "mode": "locked",
                    "enabled": False,
                    "reasons": [
                        reason("OPERATIONAL_LOCK", "Operational experiences are locked for editing.")
                    ],
                },
            }
        else:
            facets[name] = {
                "status": status,
                "editor": {
                    "mode": "edit",
                    "enabled": True,
                    "reasons": [],
                },
            }

    # ----------------------------
    # Final policy map
    # ----------------------------
    return {
        "lifecycle": {
            "current": experience.lifecycle_state,
            "can_transition_to": transitions,
        },
        "facets": facets,
        "actions": {
            "save": {
                "enabled": can_write,
                "reasons": [] if can_write else [
                    reason("INSUFFICIENT_CAPABILITY", "You do not have permission to save changes.")
                ],
            }
        },
        "explain": {
            "blocking": validation.blocking,
            "warnings": validation.warnings,
            "facet_status": validation.facet_status,
        },
    }
