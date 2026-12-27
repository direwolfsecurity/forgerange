# The service checker as the one place that checks services: a team server's
# outside address (static NAT, seen at registration, or the ladder rule), the
# team page's live status from the checker, the Check buttons, and the
# students' Range status strip. The checker is faked: no packet is sent.

import httpx
import pytest

from app.config import settings
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.self_register import reset_fail_counts
from app.services import checker_feed, checker_live

from .helpers import box, make_org, make_team


@pytest.fixture(autouse=True)
def _fresh_fail_counts():
    reset_fail_counts()
    yield
    reset_fail_counts()


def _from(address):
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, client=(address, 50000))


def _seat_firewall(db, team, seat):
    asset = RangeAsset(name=f"fp-{seat}-{team.name}", kind="firewall", zone="seat", role="Seat firewall",
                       mgmt_address="192.0.2.10", seat_network=f"192.168.{seat}.0/24", status="built")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    db.flush()
    return asset


def _inside_box(**kw):
    return box("", addresses=[{"address": "10.9.9.80", "interface": "eth0"}], **kw)


@pytest.fixture
def fake_checker(monkeypatch):
    monkeypatch.setattr(settings, "CHECKER_URL", "https://checker.example:8443")
    monkeypatch.setattr(settings, "CHECKER_TOKEN", "chk_test")
    state = {"services": {"teams": []}, "sent": [], "live": [], "presses": 0}

    def request(method, url, json=None, headers=None, timeout=None, verify=None):
        path = url.split(":8443", 1)[1]
        state["sent"].append((method, path, json))
        req = httpx.Request(method, url)
        if (method, path) == ("GET", "/v1/services"):
            return httpx.Response(200, json=state["services"], request=req)
        if (method, path) == ("POST", "/v1/services"):
            state["services"] = json
            return httpx.Response(200, json={"teams": len(json["teams"]),
                                             "services": sum(len(t["services"]) for t in json["teams"])}, request=req)
        if (method, path) == ("POST", "/v1/check"):
            state["presses"] += 1
            if state["presses"] > 1:
                return httpx.Response(429, json={"error": "too soon", "wait": 42}, request=req)
            return httpx.Response(200, json={"checked": 2, "inside_left_to_agent": 0, "results": []}, request=req)
        if method == "GET" and path.startswith("/v1/live"):
            return httpx.Response(200, json={"seq": 9, "now": "2026-12-17T20:00:00Z", "entries": state["live"]},
                                  request=req)
        if (method, path) == ("GET", "/v1/public"):
            return httpx.Response(200, json={"now": "2026-12-17T20:00:00Z", "services": [
                {"service": "resolver", "title": "Range DNS", "state": "up", "changed_at": None, "checked_at": None}]},
                request=req)
        return httpx.Response(404, json={"error": "no such call"}, request=req)

    monkeypatch.setattr(checker_feed.httpx, "request", request)
    return state


# ------------------------------------------------------------------ addresses

def test_outside_address_from_static_nat_only():
    own = [{"address": "10.9.9.80"}]
    assert checker_live.outside_seen("192.168.105.80", own) == "192.168.105.80"   # static NAT keeps .80
    assert checker_live.outside_seen("192.168.105.1", own) is None                # the firewall's own (PAT)
    assert checker_live.outside_seen("10.9.9.80", own) is None                    # no NAT at all
    assert checker_live.outside_seen("not an address", own) is None


def test_registering_through_static_nat_keeps_the_outside_address(db):
    team = make_team(db, make_org(db), name="team1")
    _seat_firewall(db, team, 105)
    res = _from("192.168.105.80").post("/api/enroll", json=_inside_box())
    assert res.status_code == 200, res.text
    asset = db.query(RangeAsset).filter(RangeAsset.name == res.json()["asset_name"]).one()
    assert {"address": "192.168.105.80", "label": "outside"} in asset.addresses
    services = checker_live.registered(db, team)
    assert [(s["address"], s["ports"]) for s in services] == [
        ("192.168.105.80", ["tcp/80"]), ("192.168.105.80", ["tcp/443"])]
    assert all(s["ping"] is False and s["step_id"] == "registered" for s in services)
    assert services[0]["id"] == f"{asset.name}-website" and services[0]["check"] == "website"


def test_ladder_rule_when_the_box_came_through_pat(db):
    team = make_team(db, make_org(db), name="team2")
    _seat_firewall(db, team, 107)
    res = _from("192.168.107.1").post("/api/enroll", json=_inside_box())
    assert res.status_code == 200, res.text
    services = checker_live.registered(db, team)
    assert services[0]["address"] == "192.168.107.80"     # company network + the same host number


# ------------------------------------------------------------------ the checker's list

def test_sync_keeps_path_services_and_replaces_registered_ones(client, db, fake_checker):
    team = make_team(db, make_org(db), name="team3")
    _seat_firewall(db, team, 201)
    _from("192.168.201.80").post("/api/enroll", json=_inside_box(services=[{"service": "website", "port": 80},
                                                                           {"service": "ssh", "port": 22}]))
    fake_checker["services"] = {"path_key": "company-ladder", "teams": [{
        "team_id": str(team.id), "name": "team3", "seat": 201, "vars": {}, "services": [
            {"id": "website", "address": "192.168.201.80", "ports": ["tcp/80"], "source": "grey", "ping": True,
             "step_id": "tier-03"},
            {"id": "old-one", "address": "192.168.201.9", "ports": ["tcp/9"], "step_id": "registered"},
        ]}]}
    checker_live.sync(db)
    sent = fake_checker["services"]
    mine = next(t for t in sent["teams"] if t["name"] == "team3")
    ids = [s["id"] for s in mine["services"]]
    assert "website" in ids and "old-one" not in ids
    # website on .80 is the path's own check already; ssh is added.
    assert [s["id"] for s in mine["services"] if s.get("step_id") == "registered"] == [f"{ids[1]}"]
    assert mine["services"][1]["ports"] == ["tcp/22"] and mine["vars"]["marker"].startswith("dw-")
    assert sent["path_key"] == "company-ladder"


def test_team_page_live_status_comes_from_the_checker(client, db, fake_checker):
    team = make_team(db, make_org(db), name="team4")
    _seat_firewall(db, team, 203)
    out = _from("192.168.203.80").post("/api/enroll", json=_inside_box()).json()
    name = out["asset_name"]
    fake_checker["live"] = [
        {"team": "team4", "service": f"{name}-website", "state": "up", "level": 3, "max_level": 3,
         "address": "192.168.203.80", "problem": "", "checked_at": "2026-12-17T20:00:00Z",
         "changed_at": "2026-12-17T19:00:00Z", "regressed": False},
        {"team": "team4", "service": f"{name}-website-443", "state": "down", "level": 0, "max_level": 3,
         "address": "192.168.203.80", "problem": "handshake: refused", "checked_at": "2026-12-17T20:00:00Z",
         "changed_at": "2026-12-17T19:55:00Z", "regressed": True},
    ]
    live = client.get(f"/api/teams/{team.id}/live")
    assert live.status_code == 200, live.text
    data = live.json()
    assert data["source"] == "checker"
    states = sorted(v["reach"] for v in data["services"].values())
    assert states == ["down", "up"]
    asset = db.query(RangeAsset).filter(RangeAsset.name == name).one()
    server = data["devices"][str(asset.id)]
    assert server["reach"] == "down" and server["regressed"] is True    # the worst of its services

    equipment = client.get(f"/api/teams/{team.id}/equipment").json()
    row = next(e for e in equipment if e["name"] == name)
    assert row["outside_address"] == "192.168.203.80"


def test_check_buttons_sync_then_check_once_a_minute(client, db, fake_checker):
    team = make_team(db, make_org(db), name="team5")
    _seat_firewall(db, team, 205)
    out = _from("192.168.205.80").post("/api/enroll", json=_inside_box()).json()
    asset = db.query(RangeAsset).filter(RangeAsset.name == out["asset_name"]).one()
    res = client.post(f"/api/teams/{team.id}/check", json={"asset_id": str(asset.id)})
    assert res.status_code == 200, res.text
    assert res.json()["checked"] == 2
    check = [b for m, p, b in fake_checker["sent"] if p == "/v1/check"][0]
    assert check == {"team": "team5", "address": "192.168.205.80"}
    assert ("POST", "/v1/services") in [(m, p) for m, p, _ in fake_checker["sent"]]
    again = client.post(f"/api/teams/{team.id}/check", json={})
    assert again.status_code == 429 and "42 s" in again.json()["detail"]


def test_students_status_strip(client, fake_checker):
    res = client.get("/api/checker/public")
    assert res.status_code == 200
    assert res.json()["services"][0]["service"] == "resolver"


def test_no_checker_means_forgerange_connects_itself(client, db, monkeypatch):
    monkeypatch.setattr(settings, "CHECKER_URL", "")
    team = make_team(db, make_org(db), name="team6")
    data = client.get(f"/api/teams/{team.id}/live").json()
    assert data["source"] == "forgerange"
    assert client.get("/api/checker/public").json()["configured"] is False


def test_inventory_shows_the_checkers_result_for_team_servers(client, db, fake_checker, monkeypatch):
    """A team server's 10.9.9.x address can't be reached from outside its
    firewall, so the inventory never pings it: it says what the checker found."""
    from app.services import range_status

    org = make_org(db)
    team = make_team(db, org)
    _seat_firewall(db, team, 105)
    res = _from("192.168.105.80").post("/api/enroll", json=_inside_box())
    assert res.status_code in (200, 201), res.text
    asset = db.query(RangeAsset).filter(RangeAsset.name == res.json()["asset_name"]).one()

    probed = []

    def fake_probe(address):
        probed.append(address)
        return {"reach": "down", "how": None, "ms": None}

    monkeypatch.setattr(range_status, "probe", fake_probe)

    def live():
        range_status.clear_cache()
        out = client.get("/api/range/status")
        assert out.status_code == 200, out.text
        return out.json()["assets"][str(asset.id)]

    # Nothing found yet: not checked, never "down".
    fake_checker["live"] = []
    assert live()["reach"] == "not_checked"

    services = checker_live.registered(db, team)
    fake_checker["live"] = [{"team": team.name, "service": s["id"], "address": s["address"], "state": "up"}
                            for s in services]
    assert live()["reach"] == "up" and live()["how"] == "service checker"

    # Another team's result for the same service id is not this server's.
    for e in fake_checker["live"]:
        e["team"] = "someone else"
    assert live()["reach"] == "not_checked"
    assert str(asset.mgmt_address) not in probed
    range_status.clear_cache()
