# app/routes/read/sensors.py

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.core.security import require_roles, require_same_org
from app.models.enums import RoleType
from app.models.experience import Experience
from app.models.sensor import Sensor
from app.models.experience_required_sensor import ExperienceRequiredSensor
from app.schemas.sensors import (
    SensorOut,
    SensorForExperienceOut,
    SensorDimensionBindingOut,
     SensorsForExperienceResponse,
)

router = APIRouter(
    prefix="/api/read/sensors",
    tags=["Sensors (Read)"],
)

# ---------------------------------------------------------------------
# List ALL sensors (global inventory)
# ---------------------------------------------------------------------

@router.get("", response_model=list[SensorOut])
def list_sensors(db: Session = Depends(get_db)):
    sensors = db.query(Sensor).all()

    return [
        SensorOut(
            id=s.id,
            key=s.key,
            type=s.type,
            display_name=s.display_name,
            version=s.version,
            emits_json=s.emits_json,
            limitations_json=s.limitations_json,
            metadata_json=s.metadata_json,
            created_at=s.created_at,
        )
        for s in sensors
    ]


# ---------------------------------------------------------------------
# List sensors REQUIRED by a specific experience
# ---------------------------------------------------------------------

@router.get(
    "/by-experience/{experience_id}",
    response_model=SensorsForExperienceResponse
)
def get_sensors_for_experience(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(RoleType.admin, RoleType.instructor)),
):
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")
    require_same_org(experience.org_id, current_user)

    sensors = (
        db.query(Sensor)
        .join(
            ExperienceRequiredSensor,
            ExperienceRequiredSensor.sensor_id == Sensor.id,
        )
        .filter(ExperienceRequiredSensor.experience_id == experience_id)
        .all()
    )

    result: list[SensorForExperienceOut] = []

    for sensor in sensors:
        bindings = [
            SensorDimensionBindingOut(
                dimension_key=s.dimension_key,
                role=s.role,
                confidence_ceiling=s.confidence_ceiling,
                assumptions_json=s.assumptions_json,
            )
            for s in sensor.dimension_support
        ]

        result.append(
            SensorForExperienceOut(
                id=sensor.id,
                key=sensor.key,
                type=sensor.type,
                display_name=sensor.display_name,
                version=sensor.version,
                dimensions=bindings,
            )
        )

    return {
        "experience_id": experience_id,
        "sensors": result,
    }