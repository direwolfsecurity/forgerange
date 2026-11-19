from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType, ExperienceMode
from app.models.organization import Organization
from app.models.experience import Experience
from app.models.anchor import Anchor
from app.models.anchor_rule import AnchorRule
from app.models.anchor_context_requirement import AnchorContextRequirement
from app.models.skill import Skill


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """Duck-typed authenticated user (routes read .role and .org_id)."""
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db: Session, name: str | None = None) -> Organization:
    org = Organization(name=name or f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_experience(
    db: Session,
    org_id=None,
    name: str | None = None,
    lifecycle_state: str = "draft",
) -> Experience:
    exp = Experience(
        name=name or f"Exp-{uuid4().hex[:8]}",
        mode=ExperienceMode.learn,
        org_id=org_id,
        lifecycle_state=lifecycle_state,
    )
    db.add(exp)
    db.flush()
    return exp


def make_anchor(
    db: Session,
    experience_id,
    key: str | None = None,
    name: str | None = None,
) -> Anchor:
    anchor = Anchor(
        experience_id=experience_id,
        key=key or f"anchor-{uuid4().hex[:8]}",
        name=name or "Test Anchor",
    )
    db.add(anchor)
    db.flush()
    return anchor


def make_anchor_rule(db: Session, anchor_id, **kwargs) -> AnchorRule:
    rule = AnchorRule(anchor_id=anchor_id, **kwargs)
    db.add(rule)
    db.flush()
    return rule


def make_skill(
    db: Session,
    key: str | None = None,
    name: str | None = None,
    framework: str = "mitre",
    domain: str = "test-domain",
    technique_id: str = "T0000",
) -> Skill:
    skill = Skill(
        key=key or f"skill-{uuid4().hex[:8]}",
        name=name or "Test Skill",
        framework=framework,
        domain=domain,
        technique_id=technique_id,
    )
    db.add(skill)
    db.flush()
    return skill


def make_anchor_context_requirement(
    db: Session,
    anchor_id,
    skill_id,
    dreyfus_level: str = "novice",
    min_instruction_scaffolding: str = "none",
    min_environment_ambiguity: str = "low",
) -> AnchorContextRequirement:
    req = AnchorContextRequirement(
        anchor_id=anchor_id,
        skill_id=skill_id,
        dreyfus_level=dreyfus_level,
        min_instruction_scaffolding=min_instruction_scaffolding,
        min_environment_ambiguity=min_environment_ambiguity,
    )
    db.add(req)
    db.flush()
    return req


def make_participant(db: Session, org_id=None):
    from app.models.participant import Participant

    participant = Participant(type="org-npc", org_id=org_id)
    db.add(participant)
    db.flush()
    return participant


def make_award(db: Session, anchor_id, participant_id, evidence_record_id=None):
    from app.models.anchor_award import AnchorAward

    award = AnchorAward(
        anchor_id=anchor_id,
        participant_id=participant_id,
        evidence_record_id=evidence_record_id,
    )
    db.add(award)
    db.flush()
    return award


def make_skill_rule(
    db: Session,
    skill_id,
    definition: dict | None = None,
    level: str = "novice",
    rule_type: str = "threshold",
) -> None:
    import json

    from sqlalchemy import text

    db.execute(
        text(
            """
            INSERT INTO forgerange.skill_rules
                (skill_id, dreyfus_level, rule_type, rule_definition)
            VALUES (:s, :lvl, :rt, CAST(:rd AS jsonb))
            """
        ),
        {
            "s": skill_id,
            "lvl": level,
            "rt": rule_type,
            "rd": json.dumps(definition or {}),
        },
    )


# ---------------------------------------------------------------------------
# Player-facing anchors (migration 008)
# ---------------------------------------------------------------------------

def make_real_user(db: Session, role: RoleType, org_id=None):
    """A persisted User (play routes resolve the participant by user id)."""
    from app.models.user import User

    user = User(
        username=f"user-{uuid4()}",
        email=f"{uuid4()}@example.com",
        password_hash="x",
        role=role,
        org_id=org_id,
    )
    db.add(user)
    db.flush()
    return user


def make_user_participant(db: Session, user):
    from app.models.participant import Participant

    participant = Participant(type="user", user_id=user.id, org_id=user.org_id)
    db.add(participant)
    db.flush()
    return participant


def make_running_session(db: Session, experience_id, participant_id, state="running"):
    """experience_sessions has no ORM model; insert the row directly."""
    from sqlalchemy import text

    return db.execute(
        text(
            """
            INSERT INTO forgerange.experience_sessions
                (experience_id, participant_id, state, started_at)
            VALUES (:e, :p, :s, now())
            RETURNING id
            """
        ),
        {"e": experience_id, "p": participant_id, "s": state},
    ).scalar_one()
