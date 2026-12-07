"""Range > Running now and Range > Logs: what is running, a teacher stopping
or extending a lab, stopping a whole server, the teacher's Kali screen, the
admin log and the merged log with its CSV."""

import csv
import io

import pytest
from starlette.websockets import WebSocketDisconnect

from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.practice import PracticeRun
from app.routes import console_proxy
from app.routes import operations as ops_routes
from runtime.practice_builder import vmid_for

from ..proxmox.helpers import NODE_BODY
from .helpers import make_user
from .test_practice_runs import FakePve, Shared, db, make_lab, make_node, play, world  # noqa: F401  (fixtures)


@pytest.fixture
def lab(client, db, world, auth_as):
    """A running lab of the world's student; the test then acts as a platform admin."""
    node = make_node(db)
    pack = make_lab(db)
    run = play(client, pack).json()
    world["worker"].run_once(wait=True)
    admin = make_user(db, RoleType.super_admin)
    auth_as(admin)
    return {"run": run, "node": node, "admin": admin, "pack": pack}


def test_students_cannot_see_running_or_logs(client, db, world):
    assert client.get("/api/operations/running").status_code == 403
    assert client.get("/api/operations/log").status_code == 403


def test_running_shows_the_lab_and_the_server_count(client, db, world, lab):
    body = client.get("/api/operations/running").json()
    row = next(r for r in body["labs"] if r["id"] == lab["run"]["id"])
    assert row["handle"] == world["student"].username
    assert row["state"] == "running" and row["server"] == "pve-practice-1" and row["bridge"] == "vmbr1001"
    assert {"id": "kali", "role": "attacker", "vmid": vmid_for("vmbr1001", 0)} in row["machines"]
    server = next(s for s in body["servers"] if s["id"] == str(lab["node"].id))
    assert server["practice"] and server["labs_running"] == 1 and server["max_labs"] == 3
    # The run's flags and plan never go to the browser.
    assert "flags" not in row and "plan" not in row


def test_teacher_stops_a_lab_and_it_is_logged(client, db, world, lab):
    run_id = lab["run"]["id"]
    r = client.post(f"/api/operations/labs/{run_id}/stop")
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "stopping"
    run = db.get(PracticeRun, run_id)
    assert run.stop_reason == "admin"
    world["worker"].run_once(wait=True)
    assert db.get(PracticeRun, run_id).state == "stopped"

    event = db.query(AdminEvent).filter(AdminEvent.kind == "lab.stop").one()
    assert event.actor_id == lab["admin"].id and event.target == world["student"].username
    assert event.server == "pve-practice-1" and event.ok
    # Stopping again: it is already over.
    assert client.post(f"/api/operations/labs/{run_id}/stop").status_code == 409


def test_teacher_can_extend_more_than_once(client, db, world, lab):
    run_id = lab["run"]["id"]
    first = db.get(PracticeRun, run_id).expires_at
    for _ in range(2):
        assert client.post(f"/api/operations/labs/{run_id}/extend").status_code == 200
    db.refresh(db.get(PracticeRun, run_id))
    assert (db.get(PracticeRun, run_id).expires_at - first).total_seconds() == 60 * 60
    assert db.query(AdminEvent).filter(AdminEvent.kind == "lab.extend").count() == 2


def test_stop_every_lab_on_a_server(client, db, world, lab):
    r = client.post(f"/api/operations/servers/{lab['node'].id}/stop-labs")
    assert r.json() == {"stopped": 1}
    assert db.get(PracticeRun, lab["run"]["id"]).state == "stopping"
    assert db.query(AdminEvent).filter(AdminEvent.kind == "server.stop_labs").one().detail == "Stopped 1 lab(s)"


class FakeConsolePve:
    def __init__(self, node_id):
        self.node_id = node_id

    def discover_node_hostname(self):
        return "pve-practice-1"

    def get_console_ticket(self, vmid, *, node_hostname=None, generate_password=False):
        return {"ticket": "PVEVNC:secret-ticket", "port": "5900", "password": "Tch3r!pw"}


def test_teacher_console_has_its_own_ticket(client, db, world, lab, monkeypatch):
    monkeypatch.setattr(console_proxy, "ProxmoxClient", FakeConsolePve)
    monkeypatch.setattr(ops_routes, "SessionLocal", Shared(db))
    monkeypatch.setattr(ops_routes, "_get_current_user_ws", lambda ws, db: lab["admin"])
    relayed = []

    async def fake_relay(websocket, *, node_id, vmid, label, minted=None):
        relayed.append(vmid)
        await websocket.accept(subprotocol="binary")
        await websocket.send_bytes(b"RFB 003.008\n")
        await websocket.close()

    monkeypatch.setattr(ops_routes, "relay_console", fake_relay)
    console_proxy._pending.clear()
    run_id = lab["run"]["id"]
    r = client.post(f"/api/operations/labs/{run_id}/console")
    assert r.status_code == 200, r.text
    assert r.json()["password"] == "Tch3r!pw" and "secret-ticket" not in r.text
    with client.websocket_connect(r.json()["ws_path"], subprotocols=["binary"]) as ws:
        assert ws.receive_bytes() == b"RFB 003.008\n"
    assert relayed == [vmid_for("vmbr1001", 0)]

    # A student's socket path cannot use a teacher's ticket, and a non-admin cannot use this socket.
    path = client.post(f"/api/operations/labs/{run_id}/console").json()["ws_path"]
    monkeypatch.setattr(ops_routes, "_get_current_user_ws", lambda ws, db: world["student"])
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(path) as ws:
            ws.receive_bytes()
    assert exc.value.code == 4401


def test_the_log_merges_labs_and_admin_lines(client, db, world, lab):
    client.post(f"/api/operations/labs/{lab['run']['id']}/stop")
    world["worker"].run_once(wait=True)
    lines = client.get("/api/operations/log", params={"hours": 24}).json()["lines"]
    kinds = {line["kind"] for line in lines}
    assert {"lab", "admin"} <= kinds
    mine = next(line for line in lines if line["id"] == f"lab:{lab['run']['id']}")
    assert mine["ok"] and mine["detail"].startswith("Stopped by a teacher")

    only_admin = client.get("/api/operations/log", params={"kind": "admin"}).json()["lines"]
    assert only_admin and all(line["kind"] == "admin" for line in only_admin)
    by_handle = client.get("/api/operations/log", params={"handle": world["student"].username[:6]}).json()["lines"]
    assert any(line["id"] == mine["id"] for line in by_handle)
    assert client.get("/api/operations/log", params={"failed": True}).json()["lines"] == [
        line for line in lines if not line["ok"]]


def test_failed_labs_show_why(client, db, world, auth_as):
    make_node(db)
    pack = make_lab(db)
    run = play(client, pack).json()
    world["pves"].clear()
    world["worker"].pve_factory = lambda nid: world["pves"].setdefault(nid, FakePve(fail_on="start"))
    world["worker"].run_once(wait=True)
    auth_as(make_user(db, RoleType.super_admin))
    lines = client.get("/api/operations/log", params={"failed": True}).json()["lines"]
    mine = next(line for line in lines if line["id"] == f"lab:{run['id']}")
    assert not mine["ok"] and mine["detail"] == db.get(PracticeRun, run["id"]).error


def test_csv_download_is_safe_for_spreadsheets(client, db, world, lab):
    db.add(AdminEvent(actor_id=lab["admin"].id, kind="server.edit", server="=cmd|' /C calc'!A0", detail="x"))
    db.flush()
    r = client.get("/api/operations/log", params={"format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows and set(rows[0]) == set(ops_routes.CSV_COLUMNS)
    assert any(row["server"] == "'=cmd|' /C calc'!A0" for row in rows)


def test_server_changes_are_logged(client, db, world, lab):
    node = client.post("/api/proxmox", json=dict(NODE_BODY, role="blue")).json()
    client.put(f"/api/proxmox/{node['id']}", json={"name": "blue-1"})
    client.delete(f"/api/proxmox/{node['id']}")
    kinds = {e.kind for e in db.query(AdminEvent).filter(AdminEvent.target == NODE_BODY["ip_address"]).all()}
    assert kinds == {"server.add", "server.edit", "server.remove"}
    edit = db.query(AdminEvent).filter(AdminEvent.kind == "server.edit").one()
    assert edit.detail == "Changed name" and "password" not in edit.detail.lower()
