# GET /api/infrastructure/services: are the background services running, and
# is anything waiting for them? Needs migration 012 (service_heartbeats).

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.models.enums import RoleType

from .helpers import make_org, make_session, make_user


def _beat(db, service, age_s, interval=15):
    db.execute(
        text(
            "INSERT INTO forgerange.service_heartbeats"
            " (service, started_at, last_beat, interval_s, host, pid, detail)"
            " VALUES (:s, now() - interval '1 hour', now() - make_interval(secs => :a),"
            "         :i, 'fr', 123, CAST('{\"busy\": false}' AS jsonb))"
            " ON CONFLICT (service) DO UPDATE SET last_beat = EXCLUDED.last_beat"
        ),
        {"s": service, "a": age_s, "i": interval},
    )


def _by_service(client):
    res = client.get("/api/infrastructure/services")
    assert res.status_code == 200, res.text
    return res.json(), {s["service"]: s for s in res.json()["services"]}


def test_every_expected_service_is_listed_even_if_it_never_ran(client, db):
    db.execute(text("DELETE FROM forgerange.service_heartbeats"))
    _, svc = _by_service(client)
    assert set(svc) == {"node_health", "session_worker", "reconciler"}
    assert all(s["state"] == "never" for s in svc.values())


def test_states_follow_the_age_of_the_last_beat(client, db):
    db.execute(text("DELETE FROM forgerange.service_heartbeats"))
    _beat(db, "node_health", 5)
    _beat(db, "session_worker", 600)
    _, svc = _by_service(client)
    assert svc["node_health"]["state"] == "alive"
    assert svc["node_health"]["detail"] == {"busy": False}
    assert svc["session_worker"]["state"] == "stale"
    assert svc["reconciler"]["state"] == "never"


def test_queue_depth_counts_queued_sessions(client, db):
    db.execute(text("DELETE FROM forgerange.service_heartbeats"))
    before, _ = _by_service(client)
    make_session(db, state="queued")
    make_session(db, state="queued")
    make_session(db, state="running")
    after, _ = _by_service(client)
    assert after["queue"]["queued"] == before["queue"]["queued"] + 2
    assert after["queue"]["oldest_queued_age_s"] is not None


@pytest.mark.parametrize("role", [RoleType.admin, RoleType.instructor, RoleType.player])
def test_other_roles_are_refused(role, auth_as, db, client):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    assert client.get("/api/infrastructure/services").status_code == 403
