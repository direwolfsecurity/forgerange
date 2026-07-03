from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType, ExperienceMode
from app.models.organization import Organization
from app.models.experience import Experience
from app.models.participant import Participant
from app.models.event import Event
from app.models.team import Team


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """Duck-typed authenticated user (routes read .role and .org_id)."""
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db: Session, name: str | None = None) -> Organization:
    org = Organization(name=name or f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_experience(db: Session, org_id, name: str | None = None) -> Experience:
    exp = Experience(
        name=name or f"Exp-{uuid4().hex[:8]}",
        mode=ExperienceMode.learn,
        org_id=org_id,
    )
    db.add(exp)
    db.flush()
    return exp


def make_participant(db: Session, org_id) -> Participant:
    p = Participant(type="user", org_id=org_id)
    db.add(p)
    db.flush()
    return p


def make_event(db: Session, org_id, name: str | None = None) -> Event:
    event = Event(name=name or f"Event-{uuid4().hex[:8]}", org_id=org_id)
    db.add(event)
    db.flush()
    return event


def make_team(db: Session, org_id, name: str | None = None) -> Team:
    team = Team(name=name or f"Team-{uuid4().hex[:8]}", org_id=org_id)
    db.add(team)
    db.flush()
    return team
