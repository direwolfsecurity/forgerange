from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType
from app.models.organization import Organization
from app.models.target import Target
from app.models.industry import Industry
from app.models.service import Service


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """Duck-typed authenticated user (routes read .role and .org_id)."""
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db: Session, name: str | None = None) -> Organization:
    org = Organization(name=name or f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_target(db: Session, org_id=None, name: str | None = None, target_type: str = "vm") -> Target:
    target = Target(
        name=name or f"Target-{uuid4().hex[:8]}",
        target_type=target_type,
        org_id=org_id,
    )
    db.add(target)
    db.flush()
    return target


def make_industry(db: Session, name: str | None = None) -> Industry:
    industry = Industry(name=name or f"Industry-{uuid4().hex[:8]}")
    db.add(industry)
    db.flush()
    return industry


def make_service(db: Session, name: str | None = None, protocol: str = "tcp") -> Service:
    service = Service(name=name or f"Service-{uuid4().hex[:8]}", protocol=protocol)
    db.add(service)
    db.flush()
    return service
