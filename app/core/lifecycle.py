# app/core/lifecycle.py
from __future__ import annotations
from app.schemas.experiences_lifecycle import ExperienceLifecycleState

_ORDER = [
    ExperienceLifecycleState.draft,
    ExperienceLifecycleState.measurable,
    ExperienceLifecycleState.publishable,
    ExperienceLifecycleState.operational,
    ExperienceLifecycleState.archived,
]

_INDEX = {s: i for i, s in enumerate(_ORDER)}

def is_adjacent_transition(frm: ExperienceLifecycleState, to: ExperienceLifecycleState) -> bool:
    return abs(_INDEX[frm] - _INDEX[to]) == 1
