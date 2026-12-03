from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, Team, User
from app.models.enums import RoleType


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, role=RoleType.instructor, org=None):
    user = User(
        username=f"u{uuid4().hex[:10]}",
        password_hash=hash_password("pw-not-used-12"),
        role=role,
        platform_roles=[role.value],
        org_id=org.id if org else None,
    )
    db.add(user)
    db.flush()
    return user


def make_team(db, org, name=None):
    team = Team(name=name or f"Team {uuid4().hex[:6]}", org_id=org.id)
    db.add(team)
    db.flush()
    return team
