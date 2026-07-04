from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.enums import RoleType
from app.models.organization import Organization
from app.models.sensor import Sensor
from app.models.dimension import Dimension
from app.models.sensor_dimension_support import SensorDimensionSupport


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    """Duck-typed authenticated user (routes read .role and .org_id)."""
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db: Session, name: str | None = None) -> Organization:
    org = Organization(name=name or f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_sensor(
    db: Session,
    key: str | None = None,
    type: str = "network",
    display_name: str = "Test Sensor",
    version: str | None = None,
) -> Sensor:
    sensor = Sensor(
        key=key or f"sensor-{uuid4().hex[:8]}",
        type=type,
        display_name=display_name,
        version=version,
    )
    db.add(sensor)
    db.flush()
    return sensor


def make_dimension(
    db: Session,
    key: str | None = None,
    name: str | None = None,
    description: str | None = None,
) -> Dimension:
    dimension = Dimension(
        key=key or f"dim-{uuid4().hex[:8]}",
        name=name or "Test Dimension",
        description=description or "Test dimension description",
    )
    db.add(dimension)
    db.flush()
    return dimension


def make_sensor_dimension_support(
    db: Session,
    sensor_id,
    dimension_key: str,
    role: str = "primary",
    confidence_ceiling: float = 0.8,
) -> SensorDimensionSupport:
    binding = SensorDimensionSupport(
        sensor_id=sensor_id,
        dimension_key=dimension_key,
        role=role,
        confidence_ceiling=confidence_ceiling,
    )
    db.add(binding)
    db.flush()
    return binding
