# app/routes/sensors.py

"""
SENSOR AUTHORING — WRITE SIDE (V2)

Sensors are a global catalog entity (no experience_id, no org_id) — unlike
anchors, there is no tenant boundary to enforce here. This module authors
the Sensor definition itself and its SensorDimensionSupport bindings (which
dimensions a sensor type generically supports). It does NOT touch
ExperienceRequiredSensor (which sensors a specific experience requires) —
that is a separate, not-yet-built feature.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db import get_db
from app.core.security import get_current_user
from app.core.policies import assert_can_read_content, assert_can_write_content
from app.models.sensor import Sensor
from app.models.sensor_dimension_support import SensorDimensionSupport
from app.schemas.sensors import (
    SensorOut,
    SensorCreate,
    SensorUpdate,
    SensorDimensionSupportCreate,
    SensorDimensionSupportOut,
)

router = APIRouter(prefix="/api/sensors", tags=["Sensors"])


# ---------------------------------------------------------------------------
# Core Sensor CRUD
# ---------------------------------------------------------------------------


@router.get("", response_model=list[SensorOut])
def list_sensors(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> list[SensorOut]:
    assert_can_read_content(user=current_user, org_id=current_user.org_id)

    sensors = db.query(Sensor).order_by(Sensor.created_at.desc()).all()
    return [SensorOut.model_validate(s, from_attributes=True) for s in sensors]


@router.post("", response_model=SensorOut, status_code=status.HTTP_201_CREATED)
def create_sensor(
    data: SensorCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> SensorOut:
    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    existing = db.query(Sensor).filter(Sensor.key == data.key).first()
    if existing:
        raise HTTPException(status_code=409, detail="Sensor key already exists")

    sensor = Sensor(**data.model_dump())
    db.add(sensor)
    db.commit()
    db.refresh(sensor)

    return SensorOut.model_validate(sensor, from_attributes=True)


@router.get("/{sensor_id}", response_model=SensorOut)
def get_sensor(
    sensor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> SensorOut:
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_read_content(user=current_user, org_id=current_user.org_id)
    return SensorOut.model_validate(sensor, from_attributes=True)


@router.patch("/{sensor_id}", response_model=SensorOut)
def update_sensor(
    sensor_id: UUID,
    data: SensorUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> SensorOut:
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(sensor, k, v)

    db.commit()
    db.refresh(sensor)
    return SensorOut.model_validate(sensor, from_attributes=True)


@router.delete("/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sensor(
    sensor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    db.delete(sensor)
    db.commit()
    return None


# ---------------------------------------------------------------------------
# Sensor Dimension Support (add + delete only — correct a binding by
# deleting and recreating, matching the anchor rules/context-requirements
# precedent)
# ---------------------------------------------------------------------------


@router.get(
    "/{sensor_id}/dimension-support",
    response_model=list[SensorDimensionSupportOut],
)
def list_sensor_dimension_support(
    sensor_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> list[SensorDimensionSupportOut]:
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_read_content(user=current_user, org_id=current_user.org_id)

    rows = (
        db.query(SensorDimensionSupport)
        .filter(SensorDimensionSupport.sensor_id == sensor_id)
        .all()
    )
    return [
        SensorDimensionSupportOut.model_validate(r, from_attributes=True)
        for r in rows
    ]


@router.post(
    "/{sensor_id}/dimension-support",
    response_model=SensorDimensionSupportOut,
    status_code=status.HTTP_201_CREATED,
)
def create_sensor_dimension_support(
    sensor_id: UUID,
    data: SensorDimensionSupportCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> SensorDimensionSupportOut:
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    binding = SensorDimensionSupport(sensor_id=sensor_id, **data.model_dump())
    db.add(binding)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Dimension support already exists for this sensor/dimension",
        )

    db.refresh(binding)
    return SensorDimensionSupportOut.model_validate(binding, from_attributes=True)


@router.delete(
    "/{sensor_id}/dimension-support/{dimension_key}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_sensor_dimension_support(
    sensor_id: UUID,
    dimension_key: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sensor = db.get(Sensor, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")

    assert_can_write_content(user=current_user, org_id=current_user.org_id)

    binding = db.get(SensorDimensionSupport, (sensor_id, dimension_key))
    if not binding:
        raise HTTPException(status_code=404, detail="Dimension support not found")

    db.delete(binding)
    db.commit()
    return None
