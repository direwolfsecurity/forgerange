from types import SimpleNamespace

def experience(state):
    return SimpleNamespace(lifecycle_state=state)

def validation(
    *,
    can_measurable=True,
    can_publishable=True,
    can_operational=True,
    blockers=None,
    warnings=None,
    facet_status=None
):
    return SimpleNamespace(
        can_enter={
            "measurable": can_measurable,
            "publishable": can_publishable,
            "operational": can_operational,
        },
        blocking=blockers or [],
        warnings=warnings or [],
        facet_status=facet_status or {}
    )
