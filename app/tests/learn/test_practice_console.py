"""The Kali console of a Practice run: the browser first asks for a console
(a one-time socket ticket and the VNC password Proxmox will ask for), then
opens the socket with that ticket, once."""

import pytest
from starlette.websockets import WebSocketDisconnect

from app.routes import console_proxy
from app.routes import practice as practice_routes
from runtime.proxmox_client import ProxmoxAPIError, ProxmoxClient
from runtime.practice_builder import vmid_for

from .test_practice_runs import Shared, db, make_lab, make_node, play, world  # noqa: F401  (fixtures)


class FakeConsolePve:
    minted: list[int] = []

    def __init__(self, node_id):
        self.node_id = node_id

    def discover_node_hostname(self):
        return "pve-practice-1"

    def get_console_ticket(self, vmid, *, node_hostname=None, generate_password=False):
        assert generate_password
        FakeConsolePve.minted.append(vmid)
        return {"ticket": "PVEVNC:secret-ticket", "port": "5900", "password": "Xy7!pass"}


@pytest.fixture
def running(client, db, world, monkeypatch):
    """A running lab, with Proxmox and the socket's own database session faked."""
    node = make_node(db)
    pack = make_lab(db)
    run = play(client, pack).json()
    world["worker"].run_once(wait=True)
    FakeConsolePve.minted = []
    monkeypatch.setattr(console_proxy, "ProxmoxClient", FakeConsolePve)
    monkeypatch.setattr(practice_routes, "SessionLocal", Shared(db))
    monkeypatch.setattr(practice_routes, "_get_current_user_ws", lambda ws, db: world["student"])
    relayed = []

    async def fake_relay(websocket, *, node_id, vmid, label, minted=None):
        relayed.append((node_id, vmid, minted))
        await websocket.accept(subprotocol="binary")
        await websocket.send_bytes(b"RFB 003.008\n")
        await websocket.close()

    monkeypatch.setattr(practice_routes, "relay_console", fake_relay)
    console_proxy._pending.clear()
    return {"run": run, "node": node, "relayed": relayed}


def test_console_gives_a_password_and_a_one_time_socket(client, running):
    run_id = running["run"]["id"]
    r = client.post(f"/api/practice/runs/{run_id}/console")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["password"] == "Xy7!pass"
    assert body["ws_path"].startswith(f"/api/practice/runs/{run_id}/console/socket?ticket=")
    # The Proxmox ticket itself never goes to the browser.
    assert "secret-ticket" not in r.text
    kali = vmid_for("vmbr1001", 0)
    assert FakeConsolePve.minted == [kali]

    with client.websocket_connect(body["ws_path"], subprotocols=["binary"]) as ws:
        assert ws.accepted_subprotocol == "binary"
        assert ws.receive_bytes() == b"RFB 003.008\n"
    node_id, vmid, minted = running["relayed"][0]
    assert node_id == running["node"].id and vmid == kali
    assert minted.ticket == "PVEVNC:secret-ticket" and minted.port == "5900"

    # Once only.
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(body["ws_path"]) as ws:
            ws.receive_bytes()
    assert exc.value.code == 4403


def test_socket_without_a_ticket_is_refused(client, running):
    run_id = running["run"]["id"]
    for path in (f"/api/practice/runs/{run_id}/console/socket",
                 f"/api/practice/runs/{run_id}/console/socket?ticket=made-up"):
        with pytest.raises(WebSocketDisconnect) as exc:
            with client.websocket_connect(path) as ws:
                ws.receive_bytes()
        assert exc.value.code == 4403
    assert running["relayed"] == []


def test_a_ticket_is_only_for_its_own_run_and_student(client, running):
    run_id = running["run"]["id"]
    ticket_id, _ = console_proxy.mint_console(node_id=running["node"].id, vmid=1, owner="practice:other:someone")
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/api/practice/runs/{run_id}/console/socket?ticket={ticket_id}") as ws:
            ws.receive_bytes()
    assert exc.value.code == 4403


def test_a_ticket_expires(client, running, monkeypatch):
    run_id = running["run"]["id"]
    path = client.post(f"/api/practice/runs/{run_id}/console").json()["ws_path"]
    for pending in console_proxy._pending.values():
        pending.expires -= console_proxy.CONSOLE_TICKET_SECONDS + 1
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(path) as ws:
            ws.receive_bytes()
    assert exc.value.code == 4403


def test_no_console_when_not_running(client, db, running, world):
    run_id = running["run"]["id"]
    client.post(f"/api/practice/runs/{run_id}/stop")
    assert client.post(f"/api/practice/runs/{run_id}/console").status_code == 409


def test_proxmox_refusing_the_console_is_a_502(client, running, monkeypatch):
    def refuse(self, vmid, **_):
        raise ProxmoxAPIError("POST nodes/x/qemu/1/vncproxy failed: HTTP 403 - Permission check failed (VM.Console)")

    monkeypatch.setattr(FakeConsolePve, "get_console_ticket", refuse)
    r = client.post(f"/api/practice/runs/{running['run']['id']}/console")
    assert r.status_code == 502 and "VM.Console" in r.json()["detail"]


def test_older_proxmox_without_generate_password_falls_back():
    client = ProxmoxClient.__new__(ProxmoxClient)
    calls = []

    def fake_post(path, data=None):
        calls.append(dict(data))
        if "generate-password" in data:
            raise ProxmoxAPIError("POST failed: HTTP 400 - {\"errors\":{\"generate-password\":\"property is not defined in schema\"}}")
        return {"ticket": "PVEVNC:t", "port": "5901"}

    client._post = fake_post
    client._node = lambda node_hostname: "pve"
    data = client.get_console_ticket(110010, node_hostname="pve", generate_password=True)
    assert data == {"ticket": "PVEVNC:t", "port": "5901"}
    assert calls == [{"websocket": 1, "generate-password": 1}, {"websocket": 1}]


def test_the_relay_answers_the_binary_subprotocol(client, running, monkeypatch):
    """Browsers drop a socket that asked for "binary" and got no subprotocol
    back: that was the blank Kali screen."""
    monkeypatch.setattr(practice_routes, "relay_console", console_proxy.relay_console)
    FakeConsolePve.ssh_host = "192.0.2.206"
    FakeConsolePve.tls_fingerprint = None
    FakeConsolePve.websocket_auth_headers = lambda self: {}
    opened = []

    def unreachable(url, **kwargs):
        opened.append((url, kwargs["subprotocols"]))
        raise OSError("no route to host")

    monkeypatch.setattr(console_proxy.websockets, "connect", unreachable)
    path = client.post(f"/api/practice/runs/{running['run']['id']}/console").json()["ws_path"]
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(path, subprotocols=["binary"]) as ws:
            assert ws.accepted_subprotocol == "binary"
            ws.receive_bytes()
    assert exc.value.code == 1011
    url, protocols = opened[0]
    assert "vncticket=PVEVNC%3Asecret-ticket" in url and "port=5900" in url and protocols == ["binary"]
