# The Range inventory as the one device list: what ForgeRange sends the
# backup server (Oxidized + rangeplay), the Ansible page's calls, and the
# devices ForgeRange adds itself when it builds something. The backup
# server is faked: tests never send a packet.

import contextlib
import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.config import settings
from app.models import Team
from app.models.admin_event import AdminEvent
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes import core_build as core_build_routes
from app.services import range_feed
from app.services.infra.core_build import Progress, read_marker
from app.services.range_autoadd import record_asset, record_backup_server, record_proxmox_server

from .helpers import make_org

BASE = "/api/range/assets"


@pytest.fixture(autouse=True)
def _no_real_sends(monkeypatch):
    """Record send_soon calls instead of starting timers."""
    calls = []
    monkeypatch.setattr(range_feed, "send_soon", lambda by="forgerange", session_factory=None: calls.append(by))
    range_feed.LAST_SEND.clear()
    yield calls
    range_feed.cancel_pending()


@pytest.fixture
def backup_server(monkeypatch):
    monkeypatch.setattr(settings, "OXIDIZED_URL", "http://oxi.example")
    monkeypatch.setattr(settings, "OXIDIZED_TOKEN", "oxi_test")


def _device(db, **over):
    values = {
        "name": f"dev-{uuid4().hex[:6]}", "kind": "router", "zone": "seat", "status": "built",
        "mgmt_address": f"192.0.2.{len(db.query(RangeAsset).all()) + 10}", "addresses": [],
        "oxidized_name": None, "oxidized_model": None, "oxidized_group": None,
    }
    values.update(over)
    asset = RangeAsset(**values)
    db.add(asset)
    db.flush()
    return asset


# ------------------------------------------------------------ what is sent

def test_feed_sends_only_devices_that_exist_and_say_why_others_are_left_out(db):
    _device(db, name="core-x", oxidized_name="core-x", oxidized_model="ios", oxidized_group="core")
    _device(db, name="fp-901", oxidized_name="fp-901", oxidized_model="asa", oxidized_group="firepower", ssh_port=2222)
    _device(db, name="rt-901", oxidized_name="rt-901", oxidized_model="ios", status="planned")
    _device(db, name="fp-902", oxidized_name="fp-902", oxidized_model="asa", status="not_deployed")
    _device(db, name="odd", oxidized_name="odd")
    _device(db, name="no-backup", oxidized_name=None, oxidized_model="ios")

    feed = range_feed.build_feed(db)
    by_name = {d["name"]: d for d in feed["devices"]}
    assert by_name["core-x"] == {"name": "core-x", "address": by_name["core-x"]["address"], "model": "ios",
                                 "group": "core", "port": 22}
    assert by_name["fp-901"]["port"] == 2222
    why = {d["name"]: d["why"] for d in feed["left_out"]}
    assert why["rt-901"] == "status is planned"
    assert why["fp-902"] == "status is not_deployed"
    assert "Oxidized model" in why["odd"]
    assert "no-backup" not in by_name and "no-backup" not in why


def test_feed_sends_team_seats(db):
    org = make_org(db)
    team = Team(name="Red, Team", org_id=org.id)
    db.add(team)
    db.flush()
    fw = _device(db, name="fp-933", kind="firewall", seat_network="192.168.133.0/24")
    db.add(TeamAsset(team_id=team.id, asset_id=fw.id))
    db.flush()
    rows = range_feed.team_rows(db)
    assert {"team": "Red  Team", "seat": 133} in rows


def test_send_puts_the_list_and_never_a_password(db, backup_server, monkeypatch):
    _device(db, name="core-y", oxidized_name="core-y", oxidized_model="ios", oxidized_group="core",
            login_user="dwadmin")
    seen = {}

    def fake_put(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        return httpx.Response(202, json={"id": "20261213T000000000000-abcdef01", "queued": True})

    monkeypatch.setattr(range_feed.httpx, "put", fake_put)
    result = range_feed.send_inventory(db, "tim")
    assert result["ok"] and result["id"].endswith("abcdef01")
    assert seen["url"] == "http://oxi.example/v1/inventory"
    assert seen["headers"]["Authorization"] == "Bearer oxi_test"
    assert seen["body"]["for"] == "tim"
    assert any(d["name"] == "core-y" for d in seen["body"]["devices"])
    text = json.dumps(seen["body"]).lower()
    assert "password" not in text and "dwadmin" not in text
    assert range_feed.last_send()["ok"] is True


def test_a_read_only_token_gets_a_plain_answer(db, backup_server, monkeypatch):
    monkeypatch.setattr(range_feed.httpx, "put", lambda *a, **k: httpx.Response(403, json={"error": "scope"}))
    result = range_feed.send_inventory(db, "tim")
    assert not result["ok"]
    assert "install.sh --token forgerange control" in result["error"]


def test_nothing_is_sent_without_a_backup_server(db, monkeypatch):
    monkeypatch.setattr(settings, "OXIDIZED_URL", None)
    assert range_feed.send_inventory(db)["error"].startswith("no backup server")


def test_changes_send_the_list_again(client, _no_real_sends):
    body = {"name": f"edge-{uuid4().hex[:4]}", "kind": "router", "zone": "core", "mgmt_address": "192.0.2.201",
            "oxidized_name": "edge-9", "oxidized_model": "IOS", "oxidized_group": "edge", "status": "built"}
    res = client.post(BASE, json=body)
    assert res.status_code == 201, res.text
    made = res.json()
    assert made["oxidized_model"] == "ios"            # lowercased
    assert made["added_by"] == "hand"
    client.put(f"{BASE}/{made['id']}", json={"ssh_port": 2200})
    client.delete(f"{BASE}/{made['id']}")
    assert len(_no_real_sends) == 3


def test_a_bad_oxidized_model_is_refused(client):
    res = client.post(BASE, json={"name": "x-1", "kind": "router", "zone": "core", "oxidized_model": "ios,evil"})
    assert res.status_code == 422


def test_export_has_the_new_columns(client):
    header = client.get(f"{BASE}/export.csv").text.splitlines()[0]
    assert "oxidized_model,oxidized_group,ssh_port" in header


# ------------------------------------------------------------ the routes

def test_sync_routes(client, db, backup_server, monkeypatch):
    monkeypatch.setattr(range_feed.httpx, "get",
                        lambda *a, **k: httpx.Response(200, json={"waiting": [], "last": {"ok": True}}))
    monkeypatch.setattr(range_feed.httpx, "put", lambda *a, **k: httpx.Response(202, json={"id": "x"}))
    state = client.get("/api/range/sync").json()
    assert state["configured"] is True and state["server"]["data"]["last"]["ok"] is True
    res = client.post("/api/range/sync")
    assert res.status_code == 200 and res.json()["ok"] is True
    assert db.query(AdminEvent).filter(AdminEvent.kind == "range.sync").count() == 1


def test_sync_without_a_backup_server_says_what_to_set(client, monkeypatch):
    monkeypatch.setattr(settings, "OXIDIZED_URL", None)
    res = client.post("/api/range/sync")
    assert res.status_code == 409
    assert "FORGERANGE_OXIDIZED_URL" in res.json()["detail"]


def test_ansible_run_goes_to_the_backup_server_with_who_asked(client, db, backup_server, monkeypatch):
    sent = {}

    def fake_request(method, url, json=None, headers=None, timeout=None):
        sent.update(method=method, url=url, body=json)
        return httpx.Response(202, json={"id": "20261213T000000000000-abcdef01", "queued": True})

    monkeypatch.setattr("app.routes.range_tools.httpx.request", fake_request)
    res = client.post("/api/range/ansible/runs",
                      json={"action": "run", "playbook": "syslog", "limit": "team_red",
                            "vars": {"dw_syslog_server": "172.16.12.30"}})
    assert res.status_code == 202, res.text
    assert sent["url"] == "http://oxi.example/v1/ansible/runs"
    assert sent["body"]["go"] is False                 # a dry run unless asked
    assert "for" in sent["body"]
    event = db.query(AdminEvent).filter(AdminEvent.kind == "range.ansible").one()
    assert "dry run: syslog on team_red" in event.detail


@pytest.mark.parametrize("body", [
    {"action": "run", "limit": "core"},                                        # no playbook
    {"action": "run", "playbook": "syslog", "limit": "--extra-vars=x"},
    {"action": "run", "playbook": "syslog", "limit": "core", "vars": {"ansible_user": "x"}},
    {"action": "lines", "limit": "core", "lines": []},
    {"action": "show", "limit": "core", "command": "configure terminal"},
    {"action": "run", "playbook": "syslog", "limit": "core", "password": "x"},  # unknown field
])
def test_bad_runs_are_refused_before_anything_is_sent(client, backup_server, monkeypatch, body):
    monkeypatch.setattr("app.routes.range_tools.httpx.request",
                        lambda *a, **k: pytest.fail("nothing should be sent"))
    assert client.post("/api/range/ansible/runs", json=body).status_code == 422


def test_run_output_ids_are_checked(client, backup_server):
    assert client.get("/api/range/ansible/runs/..%2F..%2Fetc").status_code == 404


def test_ansible_is_refused_to_players(client, auth_as):
    from .helpers import make_user
    from app.models.enums import RoleType
    auth_as(make_user(RoleType.player))
    assert client.get("/api/range/ansible").status_code == 403
    assert client.post("/api/range/sync").status_code == 403


# ------------------------------------------------------------ ForgeRange adds what it builds

def test_a_proxmox_server_is_added_once(db):
    node = SimpleNamespace(id=uuid4(), name="pve-test", ip_address="192.0.2.71", role="practice")
    asset, created = record_proxmox_server(db, node)
    assert created and asset.kind == "hypervisor" and asset.added_by == "proxmox_server"
    assert asset.role == "Proxmox server: practice labs"
    again, created = record_proxmox_server(db, node)
    assert not created and again.id == asset.id


def test_a_device_typed_in_before_is_kept_not_doubled(db):
    old = _device(db, name="pve5-by-hand", kind="hypervisor", zone="infrastructure", status="planned",
                  mgmt_address="192.0.2.75", role="Tim's own words", added_by="import")
    node = SimpleNamespace(id=uuid4(), name="pve5", ip_address="192.0.2.75", role="infrastructure")
    asset, created = record_proxmox_server(db, node)
    assert not created and asset.id == old.id
    assert asset.name == "pve5-by-hand" and asset.role == "Tim's own words"
    assert asset.status == "built"                   # moved forward
    assert asset.added_by == "proxmox_server"        # linked, so it is found again


def test_status_never_goes_back(db):
    asset, _ = record_asset(db, added_by="core_build", added_ref="h/1", name="box", kind="container",
                            zone="grey", mgmt_address="192.0.2.90", status="verified")
    asset, _ = record_asset(db, added_by="core_build", added_ref="h/1", name="box", kind="container",
                            zone="grey", mgmt_address="192.0.2.90", status="building")
    assert asset.status == "verified"


def test_a_name_in_use_elsewhere_gets_a_new_name(db):
    _device(db, name="ca", mgmt_address="192.0.2.120")
    asset, created = record_asset(db, added_by="core_build", added_ref="192.0.2.5/101", name="ca",
                                  kind="container", zone="grey", mgmt_address="192.0.2.121", host="192.0.2.5")
    assert created and asset.name == "ca-192.0.2.5"


def test_backup_server_by_name(db):
    asset, created = record_backup_server(db, "pbs.example")
    assert created and asset.mgmt_address is None and "pbs.example" in asset.notes


def test_build_core_asset_markers():
    p = Progress()
    assert read_marker("@@asset root-a 100 172.16.11.11 grey", p)
    read_marker("@@asset root-a 100 172.16.11.11 grey", p)        # said twice: kept once
    read_marker("@@asset ;rm 101 1.2.3.4 grey", p)               # bad name: ignored
    read_marker("@@asset x abc 1.2.3.4 grey", p)                 # bad ID: ignored
    read_marker("@@asset control 110 172.16.12.40 white", p)
    assert [a["name"] for a in p.assets] == ["root-a", "control"]


def test_a_real_build_records_its_boxes(db, _no_real_sends):
    job = core_build_routes.BuildJob(id="j1", ip="192.0.2.5", go=True, follow_only=False, standalone=False)
    job.state = "done"
    job.progress.checks_failed = 0
    job.progress.assets = [{"name": "resolver", "ctid": "105", "ip": "192.0.2.110", "net": "grey"},
                           {"name": "control", "ctid": "110", "ip": "192.0.2.140", "net": "white"}]
    core_build_routes._record_assets(job, lambda: contextlib.nullcontext(db))
    resolver = db.query(RangeAsset).filter(RangeAsset.added_ref == "192.0.2.5/105").one()
    assert (resolver.kind, resolver.zone, resolver.status) == ("container", "grey", "verified")
    assert db.query(RangeAsset).filter(RangeAsset.added_ref == "192.0.2.5/110").one().zone == "white"
    assert db.query(RangeAsset).filter(RangeAsset.added_ref == "host:192.0.2.5").one().kind == "hypervisor"
    assert "core-build" in _no_real_sends


def test_a_test_grey_leaves_the_live_greys_rows_alone(db):
    boxes = [{"name": "resolver", "ctid": "105", "ip": "192.0.2.160", "net": "grey"}]
    lines = []
    for n, (host, standalone, checks) in enumerate([("192.0.2.7", False, 0), ("192.0.2.8", True, 3),
                                                    ("192.0.2.8", True, 0)]):
        job = core_build_routes.BuildJob(id=f"t{n}", ip=host, go=True, follow_only=False, standalone=standalone)
        extra = [{"name": "checker", "ctid": "121", "ip": "192.0.2.161", "net": "white"}] if standalone else []
        job.state, job.progress.checks_failed, job.progress.assets = "done", checks, boxes + extra
        core_build_routes._record_assets(job, lambda: contextlib.nullcontext(db))
        lines += job.progress.lines
    live = db.query(RangeAsset).filter(RangeAsset.mgmt_address == "192.0.2.160").one()
    assert (live.added_ref, live.status) == ("192.0.2.7/105", "verified")
    assert sum("this is a test build" in line for line in lines) == 2
    # A box the live grey has no row for stays out too: its address belongs to the live range.
    assert db.query(RangeAsset).filter(RangeAsset.mgmt_address == "192.0.2.161").count() == 0


def test_a_first_grey_without_a_core_switch_is_recorded_and_updated(db):
    for n, checks in enumerate([2, 0]):
        job = core_build_routes.BuildJob(id=f"s{n}", ip="192.0.2.9", go=True, follow_only=False, standalone=True)
        job.state, job.progress.checks_failed = "done", checks
        job.progress.assets = [{"name": "checker", "ctid": "121", "ip": "192.0.2.170", "net": "white"}]
        core_build_routes._record_assets(job, lambda: contextlib.nullcontext(db))
    row = db.query(RangeAsset).filter(RangeAsset.added_ref == "192.0.2.9/121").one()
    assert (row.role, row.status) == ("Service checker", "verified")


def test_a_test_mode_build_records_nothing(db):
    job = core_build_routes.BuildJob(id="j2", ip="192.0.2.6", go=False, follow_only=False, standalone=False)
    job.state = "done"
    job.progress.test_mode = True
    job.progress.assets = [{"name": "ca", "ctid": "101", "ip": "192.0.2.150", "net": "grey"}]
    core_build_routes._record_assets(job, lambda: contextlib.nullcontext(db))
    assert db.query(RangeAsset).filter(RangeAsset.added_ref == "192.0.2.6/101").count() == 0
