from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, Team, TeamMember, User
from app.models.enums import RoleType
from app.models.range_asset import RangeAsset


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, role=RoleType.instructor, org=None, password="pw-not-used-12", **kw):
    user = User(
        username=f"u{uuid4().hex[:10]}",
        password_hash=hash_password(password),
        role=role,
        platform_roles=[role.value],
        org_id=org.id if org else None,
        **kw,
    )
    db.add(user)
    db.flush()
    return user


def make_team(db, org, name=None):
    team = Team(name=name or f"Team {uuid4().hex[:6]}", org_id=org.id)
    db.add(team)
    db.flush()
    return team


def join(db, team, user):
    db.add(TeamMember(team_id=team.id, user_id=user.id))
    db.flush()


def make_firewall(db, seat: int, tag: str | None = None):
    tag = tag or uuid4().hex[:6]
    asset = RangeAsset(
        name=f"fp-{seat}-{tag}",
        kind="firewall",
        zone="seat",
        role=f"Seat firewall {seat}",
        mgmt_address="192.0.2.10",
        seat_network=f"192.168.{seat}.0/24",
        status="built",
    )
    db.add(asset)
    db.flush()
    return asset
