"""The next step of each team server."""

from datetime import datetime, timedelta, timezone

from app.models import TeamAsset
from app.models.admin_event import AdminEvent
from app.models.proxmox_signin import ProxmoxSignin

from .test_routes import server, user  # noqa: F401 (fixtures)

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


def event(db, asset, kind, hours, ok=True):
    db.add(AdminEvent(kind=kind, server=asset.name, ok=ok, detail="", at=T0 + timedelta(hours=hours)))
    db.flush()


def one_login(db, asset):
    db.add(ProxmoxSignin(asset_id=asset.id, client_id=str(asset.id), secret_hash="x", issuer="x", origin="x",
                         fingerprint="x", signing_key_encrypted="x"))
    db.flush()


def next_of(client, asset):
    return next(r["next"] for r in client.get("/api/team-proxmox/servers").json() if r["asset_id"] == str(asset.id))


def test_each_state_has_one_next_step(client, db, server):  # noqa: F811
    assert next_of(client, server) == "set_up"
    event(db, server, "server.lockdown", 1, ok=False)
    assert next_of(client, server) == "set_up"           # it stopped half way
    event(db, server, "server.lockdown", 2)
    assert next_of(client, server) == "one_login"
    one_login(db, server)
    event(db, server, "server.one_login", 3)
    assert next_of(client, server) == "lock_again"
    event(db, server, "server.lockdown", 4)
    assert next_of(client, server) == "ready"
    db.query(TeamAsset).filter(TeamAsset.asset_id == server.id).delete()
    server.zone = "seat"
    db.flush()
    assert next_of(client, server) == "team"
