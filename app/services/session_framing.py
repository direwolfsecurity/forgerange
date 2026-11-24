# app/services/session_framing.py
#
# What a session runs at, and what an award earns because of it.
# Design: docs/design/difficulty_and_perspective.md.
#
#   choose_framing   pure: assigned by the instructor, or chosen by the player,
#                    resolved through the experience-profile descriptor
#   load_descriptors read the profile + scales files an experience points at
#   award_context    the small record frozen onto an award
#   eligible_levels  pure: which skill levels an award can earn
#   framing_for_award (DB) which session an award belongs to

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.experience_profile import (
    DescriptorError,
    LEVELS,
    load_json,
    resolve,
    validate_profile,
)

CONFIG_ROOT = Path(__file__).resolve().parents[2] / "config"
_KEY = re.compile(r"^[a-z0-9_]+$")
DEFAULT_LEVEL = "novice"
DEFAULT_PERSPECTIVE = "offensive"


class FramingConflict(ValueError):
    """The request disagrees with what the instructor assigned."""


@dataclass(frozen=True)
class Assignment:
    perspective: str | None
    level: str | None
    assigned_by: UUID | None

    @property
    def present(self) -> bool:
        return bool(self.perspective or self.level)


@dataclass(frozen=True)
class FramingChoice:
    perspective: str
    level: str
    source: str  # chosen | assigned
    assigned_by: UUID | None
    snapshot: dict


def load_descriptors(key: str, *, config_root: Path = CONFIG_ROOT) -> tuple[dict, dict]:
    """(profile, scales) for an experience's profile key. The key is a folder
    name under config/experiences/, so it may not contain anything else."""
    if not isinstance(key, str) or not _KEY.match(key):
        raise DescriptorError(f"invalid profile key {key!r}: use lowercase letters, digits and _")
    path = config_root / "experiences" / key / "profile.json"
    if not path.is_file():
        raise DescriptorError(f"no profile found for '{key}'")
    profile = load_json(path)
    if profile.get("experience_key") != key:
        raise DescriptorError(
            f"profile folder '{key}' declares experience_key {profile.get('experience_key')!r}; "
            "they must match (the session records the key and the engine reloads by it)"
        )
    scales = load_json(config_root / "difficulty" / "scales.json")
    validate_profile(profile, scales)
    return profile, scales


def choose_framing(
    profile: dict,
    scales: dict,
    *,
    assignment: Assignment | None,
    perspective: str | None,
    level: str | None,
) -> FramingChoice:
    """An instructor's assignment fixes what it names; a player may restate it
    but not change it. Anything the assignment leaves open is the player's
    choice, or the default."""
    assigned = assignment is not None and assignment.present

    for name, given, fixed in (
        ("perspective", perspective, assignment.perspective if assigned else None),
        ("level", level, assignment.level if assigned else None),
    ):
        if fixed and given and given != fixed:
            raise FramingConflict(
                f"Your instructor assigned the {name} '{fixed}'; it cannot be changed to '{given}'."
            )

    offered = sorted(profile["perspectives"])
    default_perspective = DEFAULT_PERSPECTIVE if DEFAULT_PERSPECTIVE in offered else offered[0]
    chosen_perspective = (assignment.perspective if assigned and assignment.perspective else None) \
        or perspective or default_perspective
    chosen_level = (assignment.level if assigned and assignment.level else None) \
        or level or DEFAULT_LEVEL

    snapshot = resolve(profile, scales, perspective=chosen_perspective, level=chosen_level)
    return FramingChoice(
        perspective=chosen_perspective,
        level=chosen_level,
        source="assigned" if assigned else "chosen",
        assigned_by=assignment.assigned_by if assigned else None,
        snapshot=snapshot,
    )


def award_context(session_id: UUID, snapshot: dict) -> dict:
    """What an award freezes about how it was earned."""
    return {
        "session_id": str(session_id),
        "level": snapshot["level"],
        "instruction_level": snapshot["instruction_level"],
        "environment_level": snapshot["environment_level"],
        "perspective": snapshot["perspective"],
        "descriptor_hash": snapshot["descriptor_hash"],
    }


def eligible_levels(played: str | None, declared: set[str]) -> list[str]:
    """Skill levels an award can earn: those the anchor declares that are at or
    below the level played. With no readable framing, novice only (as before)."""
    if played not in LEVELS:
        return [DEFAULT_LEVEL]
    cap = LEVELS.index(played)
    return [lvl for lvl in LEVELS if lvl in declared and LEVELS.index(lvl) <= cap]


def session_id_from_statement(raw_statement: dict | None) -> UUID | None:
    """The session an xAPI statement says it came from, if it names one."""
    from runtime.evidence.engine import EXT_SESSION

    try:
        value = ((raw_statement or {}).get("context") or {}).get("extensions", {}).get(EXT_SESSION)
        return UUID(str(value)) if value else None
    except (ValueError, AttributeError, TypeError):
        return None


def framing_for_award(
    db: Session,
    *,
    participant_id: UUID,
    experience_id: UUID,
    at: datetime,
    session_id: UUID | None = None,
) -> dict | None:
    """The framing of the session an award belongs to, or None.

    If the evidence names its session (an xAPI context extension) that session
    is used, provided it is this participant's on this experience. Otherwise the
    one whose run covers the evidence time: a participant has at most one active
    session at a time.
    """
    base = (
        "SELECT id, dreyfus_level, instruction_level, environment_level,"
        " perspective, framing_hash FROM forgerange.experience_sessions"
        " WHERE participant_id = :p AND experience_id = :e AND dreyfus_level IS NOT NULL"
    )
    row = None
    if session_id is not None:
        row = db.execute(
            text(base + " AND id = :s"),
            {"p": participant_id, "e": experience_id, "s": session_id},
        ).one_or_none()
    if row is None:
        row = db.execute(
            text(
                base
                + " AND COALESCE(started_at, created_at) <= :at"
                  " AND (ended_at IS NULL OR ended_at >= :at)"
                  " ORDER BY COALESCE(started_at, created_at) DESC LIMIT 1"
            ),
            {"p": participant_id, "e": experience_id, "at": at},
        ).one_or_none()
    if row is None:
        return None
    return {
        "session_id": str(row.id),
        "level": row.dreyfus_level,
        "instruction_level": row.instruction_level,
        "environment_level": row.environment_level,
        "perspective": row.perspective,
        "descriptor_hash": row.framing_hash,
    }
