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
    team = Team(name=name or f"team{uuid4().hex[:6]}", org_id=org.id)
    db.add(team)
    db.flush()
    return team


def box(code, **kw) -> dict:
    """What dw-register sends. Documentation addresses (RFC 5737) only."""
    body = {
        "code": code,
        "hostname": "web01",
        "machine_id": uuid4().hex,
        "kind": "vm",
        "platform": "Ubuntu 24.04.1 LTS",
        "role": "Company website",
        "login_user": "student",
        "addresses": [{"address": "192.0.2.80", "interface": "ens18"}],
        "services": [
            {"service": "website", "port": 80},
            {"service": "website", "port": 443},
        ],
        "package": "direwolf-register",
        "package_version": "0.1.0",
    }
    body.update(kw)
    return body
