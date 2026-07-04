#/app/tests/sensors/test_sensors_schema_gaps.py
#
# Regression coverage for gaps closed alongside sensor authoring:
# - sensor.type and sensor_dimension_support.role are both DB CHECK
#   constrained but were previously unvalidated at the Pydantic layer —
#   without the Literal types added here, an invalid value would 500 with
#   a raw IntegrityError instead of a clean 422 (same class of rough edge
#   already fixed for targets/anchors).
# - duplicate (sensor_id, dimension_key) bindings must 409, not 500.
# - deleting a sensor must cascade its dimension-support rows.

from app.models.enums import RoleType
from app.models.sensor import Sensor
from app.models.sensor_dimension_support import SensorDimensionSupport

from .helpers import make_user, make_org, make_sensor, make_dimension


def test_create_sensor_invalid_type_returns_422(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/sensors",
        json={"key": "bad-sensor", "type": "bogus", "display_name": "Bad"},
    )
    assert res.status_code == 422, res.text


def test_create_dimension_support_invalid_role_returns_422(auth_as, db, client):
    org = make_org(db)
    sensor = make_sensor(db)
    dimension = make_dimension(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/sensors/{sensor.id}/dimension-support",
        json={
            "dimension_key": dimension.key,
            "role": "bogus",
            "confidence_ceiling": 0.5,
        },
    )
    assert res.status_code == 422, res.text


def test_duplicate_dimension_support_conflicts(auth_as, db, client):
    org = make_org(db)
    sensor = make_sensor(db)
    dimension = make_dimension(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    payload = {
        "dimension_key": dimension.key,
        "role": "primary",
        "confidence_ceiling": 0.7,
    }

    res = client.post(f"/api/sensors/{sensor.id}/dimension-support", json=payload)
    assert res.status_code == 201, res.text

    res = client.post(f"/api/sensors/{sensor.id}/dimension-support", json=payload)
    assert res.status_code == 409, res.text


def test_delete_sensor_cascades_dimension_support(auth_as, db, client):
    org = make_org(db)
    sensor = make_sensor(db)
    dimension = make_dimension(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        f"/api/sensors/{sensor.id}/dimension-support",
        json={
            "dimension_key": dimension.key,
            "role": "secondary",
            "confidence_ceiling": 0.6,
        },
    )
    assert res.status_code == 201, res.text

    res = client.delete(f"/api/sensors/{sensor.id}")
    assert res.status_code == 204, res.text

    assert db.get(Sensor, sensor.id) is None
    assert db.get(SensorDimensionSupport, (sensor.id, dimension.key)) is None
