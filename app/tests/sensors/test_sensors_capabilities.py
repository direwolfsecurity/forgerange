#/app/tests/sensors/test_sensors_capabilities.py
#
# Sensors are a global catalog entity (no org_id column) — unlike targets
# and anchors, there is no per-object org-boundary to test here. These
# tests only lock in the content:read/content:write capability gate.

from app.models.enums import RoleType

from .helpers import make_user, make_org, make_sensor, make_dimension


def test_player_cannot_list_sensors(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.player, org_id=org.id))

    res = client.get("/api/sensors")
    assert res.status_code == 403, res.text


def test_observer_cannot_create_sensor(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.observer, org_id=org.id))

    res = client.post(
        "/api/sensors",
        json={"key": "s1", "type": "network", "display_name": "Sensor 1"},
    )
    assert res.status_code == 403, res.text


def test_instructor_can_read_and_write_sensors(auth_as, db, client):
    org = make_org(db)
    dimension = make_dimension(db)
    db.commit()

    auth_as(make_user(RoleType.instructor, org_id=org.id))

    res = client.post(
        "/api/sensors",
        json={"key": "s1", "type": "network", "display_name": "Sensor 1"},
    )
    assert res.status_code == 201, res.text
    sensor_id = res.json()["id"]

    res = client.get("/api/sensors")
    assert res.status_code == 200, res.text
    assert any(s["id"] == sensor_id for s in res.json())

    res = client.get(f"/api/sensors/{sensor_id}")
    assert res.status_code == 200, res.text

    res = client.patch(
        f"/api/sensors/{sensor_id}", json={"display_name": "Renamed Sensor"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["display_name"] == "Renamed Sensor"

    res = client.post(
        f"/api/sensors/{sensor_id}/dimension-support",
        json={
            "dimension_key": dimension.key,
            "role": "primary",
            "confidence_ceiling": 0.9,
        },
    )
    assert res.status_code == 201, res.text

    res = client.get(f"/api/sensors/{sensor_id}/dimension-support")
    assert res.status_code == 200, res.text
    assert len(res.json()) == 1

    res = client.delete(f"/api/sensors/{sensor_id}/dimension-support/{dimension.key}")
    assert res.status_code == 204, res.text

    res = client.delete(f"/api/sensors/{sensor_id}")
    assert res.status_code == 204, res.text


def test_admin_can_read_and_write_sensors(auth_as, db, client):
    org = make_org(db)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    res = client.post(
        "/api/sensors",
        json={"key": "s2", "type": "host", "display_name": "Sensor 2"},
    )
    assert res.status_code == 201, res.text


def test_super_admin_bypasses(auth_as, db, client):
    auth_as(make_user(RoleType.super_admin, org_id=None))

    res = client.post(
        "/api/sensors",
        json={"key": "s3", "type": "ids", "display_name": "Sensor 3"},
    )
    assert res.status_code == 201, res.text

    res = client.get("/api/sensors")
    assert res.status_code == 200, res.text
