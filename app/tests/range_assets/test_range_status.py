# Live status and the one-address-one-device rule. The network and the
# backup server are faked: tests never send a packet.

from uuid import uuid4

import httpx
import pytest

from app.config import settings
from app.services import range_status

from .helpers import CORE, unique

BASE = "/api/range/assets"


@pytest.fixture(autouse=True)
def _fresh_cache():
    range_status.clear_cache()
    yield
    range_status.clear_cache()


def _asset(client, **over):
    body = unique(CORE)
    body.update(over)
    res = client.post(BASE, json=body)
    assert res.status_code == 201, res.text
    return res.json()


def test_second_device_on_an_address_is_refused(client):
    first = _asset(client, mgmt_address="192.0.2.10", addresses=[])
    res = client.post(BASE, json={**unique(CORE), "mgmt_address": "192.0.2.11",
                                  "addresses": [{"address": "192.0.2.10"}]})
    assert res.status_code == 409
    assert first["name"] in res.json()["detail"]

    # Editing a device to take another's address is refused too, but a
    # device keeping its own address is fine.
    second = _asset(client, mgmt_address="192.0.2.12", addresses=[])
    assert client.put(f"{BASE}/{second['id']}", json={"mgmt_address": "192.0.2.10"}).status_code == 409
    assert client.put(f"{BASE}/{first['id']}", json={"role": "still here"}).status_code == 200


def test_import_refuses_shared_addresses(client):
    tag = uuid4().hex[:6]
    _asset(client, name=f"saved-{tag}", mgmt_address="198.51.100.7", addresses=[])
    csv = (
        "name,kind,zone,mgmt_address,addresses\n"
        f"a-{tag},vm,grey,198.51.100.8,\n"
        f"b-{tag},vm,grey,198.51.100.9,198.51.100.8\n"   # clashes with a- in the file
        f"c-{tag},vm,grey,198.51.100.7,\n"                # clashes with a saved device
    )
    out = client.post(f"{BASE}/import", json={"csv": csv, "apply": True}).json()
    assert out["applied"] is False
    assert {(e["name"], e["line"]) for e in out["errors"]} == {(f"b-{tag}", 3), (f"c-{tag}", 4)}
    assert any(f"a-{tag}" in e["message"] for e in out["errors"])

    # Moving an address from a saved device to another in the same file is
    # fine: the saved one is replaced by its row in the file.
    csv = (
        "name,kind,zone,mgmt_address\n"
        f"saved-{tag},vm,grey,198.51.100.20\n"
        f"c-{tag},vm,grey,198.51.100.7\n"
    )
    out = client.post(f"{BASE}/import", json={"csv": csv, "apply": True}).json()
    assert out["errors"] == [] and out["applied"] is True


def test_status_checks_live_devices_and_reads_backups(client, monkeypatch):
    live = _asset(client, mgmt_address="192.0.2.21", addresses=[], status="built", oxidized_name="core")
    gone = _asset(client, mgmt_address="192.0.2.22", addresses=[], status="built", oxidized_name="fp-x")
    spare = _asset(client, mgmt_address="192.0.2.23", addresses=[], status="not_deployed", oxidized_name=None)

    probed = []

    def fake_probe(address):
        probed.append(address)
        if address == "192.0.2.21":
            return {"reach": "up", "how": "ping", "ms": 1.2}
        return {"reach": "down", "how": None, "ms": None}

    monkeypatch.setattr(range_status, "probe", fake_probe)
    monkeypatch.setattr(settings, "OXIDIZED_URL", "http://oxi.example")
    monkeypatch.setattr(settings, "OXIDIZED_TOKEN", "oxi_test")

    def fake_get(url, headers, timeout):
        assert url == "http://oxi.example/v1/status"
        assert headers["Authorization"] == "Bearer oxi_test"
        return httpx.Response(200, json={
            "healthy": False, "devices": 2, "ok": 1, "failing": ["fp-x"], "late": [],
            "nodes": [
                {"name": "core", "full_name": "core/core", "status": "success", "last_end": "2026-12-03T10:00:00Z"},
                {"name": "fp-x", "full_name": "fp/fp-x", "status": "no_connection", "last_end": None},
            ],
        })

    monkeypatch.setattr(range_status.httpx, "get", fake_get)

    res = client.get("/api/range/status")
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["oxidized"]["configured"] is True and out["oxidized"]["failing"] == ["fp-x"]
    a = out["assets"]
    assert a[live["id"]]["reach"] == "up" and a[live["id"]]["backup"]["status"] == "success"
    assert a[gone["id"]]["reach"] == "down" and a[gone["id"]]["backup"]["status"] == "no_connection"
    assert a[spare["id"]]["reach"] == "not_checked" and a[spare["id"]]["backup"] is None
    assert "192.0.2.23" not in probed

    # Cached: a second read does not probe again; refresh does.
    count = len(probed)
    client.get("/api/range/status")
    assert len(probed) == count
    client.get("/api/range/status", params={"refresh": "true"})
    assert len(probed) > count


def test_backup_server_down_never_breaks_the_page(client, monkeypatch):
    _asset(client, mgmt_address="192.0.2.31", addresses=[], status="built")
    monkeypatch.setattr(range_status, "probe", lambda address: {"reach": "up", "how": "tcp/22", "ms": 3.0})
    monkeypatch.setattr(settings, "OXIDIZED_URL", "http://oxi.example")
    monkeypatch.setattr(settings, "OXIDIZED_TOKEN", "oxi_test")

    def boom(*args, **kwargs):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(range_status.httpx, "get", boom)
    out = client.get("/api/range/status").json()
    assert out["oxidized"]["error"] == "the backup server is not answering"
    assert all(v["backup"] is None for v in out["assets"].values())

    # Not set up at all: no error, just no backups.
    monkeypatch.setattr(settings, "OXIDIZED_URL", None)
    out = client.get("/api/range/status", params={"refresh": "true"}).json()
    assert out["oxidized"]["configured"] is False and out["oxidized"]["error"] is None


def test_status_is_platform_admin_only(client, auth_as):
    from app.models.enums import RoleType
    from .helpers import make_user

    auth_as(make_user(RoleType.instructor))
    assert client.get("/api/range/status").status_code == 403


def test_tcp_connect_and_ping_against_this_machine():
    # A real socket check against a port this test opens, no network needed.
    import socket

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    try:
        assert range_status.tcp_connect("127.0.0.1", port) is not None
    finally:
        server.close()
    try:
        ms = range_status.ping("127.0.0.1")
    except PermissionError:
        pytest.skip("ping sockets are not allowed here")
    assert ms is not None


def test_backup_server_403_says_why(monkeypatch):
    monkeypatch.setattr(settings, "OXIDIZED_URL", "http://oxi.example")
    monkeypatch.setattr(settings, "OXIDIZED_TOKEN", "oxi_test")

    # Its nginx turns this address away: plain text, not JSON.
    monkeypatch.setattr(range_status.httpx, "get",
                        lambda url, **kw: httpx.Response(403, text="403: your address (10.0.0.8) may not use this server."))
    error = range_status.oxidized_status()["error"]
    assert "does not let this address in" in error and "WHITECELL" in error

    # Its API refuses the token's scope: JSON with the reason.
    monkeypatch.setattr(range_status.httpx, "get",
                        lambda url, **kw: httpx.Response(403, json={"error": "token forgerange has scope read; this needs config"}))
    assert "has scope read" in range_status.oxidized_status()["error"]
