"""Admin > Range > Service checker: ForgeRange sends a path's services and
each team's marker to the range service checker, starts and pauses its
rounds, and shows its board. The checker is faked: tests never send a packet."""

from uuid import uuid4

import httpx
import pytest

from app.config import settings
from app.main import app
from app.core.security import get_current_user
from app.models import RangeAsset, TeamAsset
from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.models.self_register import TeamMarker
from app.services import checker_feed

from .helpers import learn_zip, make_org, make_team, make_user, path_files, path_meta


def _meta():
    meta = path_meta()
    meta["steps"][0]["services"] = [
        {"id": "website", "title": "Website", "address": "192.168.{seat}.80", "ports": ["tcp/80"], "from": "grey"},
    ]
    return meta


@pytest.fixture
def school(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    eve = make_user(db, RoleType.player, org)
    team = make_team(db, org, alice, name="Acme")
    other = make_team(db, org, eve, name="Zeta & Co")
    return {"org": org, "teacher": teacher, "team": team, "other": other}


@pytest.fixture
def fake_checker(monkeypatch):
    """A checker that remembers what it was sent."""
    monkeypatch.setattr(settings, "CHECKER_URL", "https://checker.example:8443")
    monkeypatch.setattr(settings, "CHECKER_TOKEN", "chk_test")
    sent = []
    state = {"clock": {"running": False, "round": 0, "round_minutes": 15}}

    def request(method, url, json=None, headers=None, timeout=None, verify=None):
        path = url.split(":8443", 1)[1]
        sent.append((method, path, json, headers))
        req = httpx.Request(method, url)
        if headers.get("Authorization") != "Bearer chk_test":
            return httpx.Response(401, json={"error": "token"}, request=req)
        if (method, path) == ("POST", "/v1/services"):
            return httpx.Response(200, json={"teams": len(json["teams"]),
                                             "services": sum(len(t["services"]) for t in json["teams"])}, request=req)
        if (method, path) == ("POST", "/v1/clock"):
            state["clock"].update(running=json["running"], round_minutes=json.get("round_minutes", 15))
            return httpx.Response(200, json=state["clock"], request=req)
        if (method, path) == ("POST", "/v1/rounds"):
            state["clock"]["round"] += 1
            return httpx.Response(200, json={"round": state["clock"]["round"], "results": [{}, {}]}, request=req)
        if (method, path) == ("GET", "/v1/status"):
            return httpx.Response(200, json={"healthy": True, "items": []}, request=req)
        if (method, path) == ("GET", "/v1/info"):
            return httpx.Response(200, json={"clock": state["clock"], "teams": 1, "services": 1}, request=req)
        if (method, path) == ("GET", "/v1/board"):
            return httpx.Response(200, json={"round": 1, "teams": ["Acme"], "services": ["website"],
                                             "cells": {"Acme": {"website": {"level": 3, "max_level": 4}}}},
                                  request=req)
        return httpx.Response(404, json={"error": "no such call"}, request=req)

    monkeypatch.setattr(checker_feed.httpx, "request", request)
    return sent


def _load_path(client, school, db):
    asset = RangeAsset(name=f"fp-105-{uuid4().hex[:6]}", kind="firewall", zone="seat", role="Seat firewall",
                       mgmt_address="192.0.2.10", seat_network="192.168.105.0/24", status="built")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=school["team"].id))
    db.add(TeamMarker(team_id=school["team"].id, marker="dw-0123456789abcdef"))
    db.flush()
    admin = app.dependency_overrides[get_current_user]   # the default super admin
    app.dependency_overrides[get_current_user] = lambda: school["teacher"]
    answer = client.post("/api/paths/library/upload",
                         files={"file": ("l.zip", learn_zip({"test-ladder": path_files(_meta())}), "application/zip")})
    assert answer.status_code == 200 and answer.json()["problems"] == [], answer.text
    path_id = answer.json()["loaded"][0]["id"]
    for team in (school["team"], school["other"]):
        client.put(f"/api/paths/{path_id}/signoffs", json={"step_id": "tier-1", "team_id": str(team.id),
                                                          "passed": True})
    app.dependency_overrides[get_current_user] = admin
    return path_id


def test_not_set_up_says_so(client, monkeypatch):
    monkeypatch.setattr(settings, "CHECKER_URL", None)
    monkeypatch.setattr(settings, "CHECKER_TOKEN", None)
    assert client.get("/api/checker").json()["configured"] is False
    answer = client.post("/api/checker/clock", json={"running": True})
    assert answer.status_code == 409 and "FORGERANGE_CHECKER_URL" in answer.json()["detail"]


def test_send_services_with_markers(client, school, db, fake_checker):
    path_id = _load_path(client, school, db)
    answer = client.post("/api/checker/services", json={"path_id": path_id})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    # "Zeta & Co" is a name the checker can't take: left out and named.
    assert body == {"teams": 1, "services": 1, "markers": 1, "left_out": ["Zeta & Co"]}
    method, path, sent, headers = fake_checker[-1]
    assert (method, path) == ("POST", "/v1/services")
    [acme] = sent["teams"]
    assert acme["name"] == "Acme" and acme["seat"] == 105
    assert acme["vars"] == {"marker": "dw-0123456789abcdef"}
    [web] = acme["services"]
    assert web["address"] == "192.168.105.80" and web["source"] == "grey" and web["since"]
    event = db.query(AdminEvent).filter(AdminEvent.kind == "checker.services").one()
    assert "1 with a marker" in event.detail and "Zeta & Co" in event.detail


def test_clock_round_and_overview(client, db, fake_checker):
    clock = client.post("/api/checker/clock", json={"running": True, "round_minutes": 10}).json()
    assert clock["running"] is True and clock["round_minutes"] == 10
    assert client.post("/api/checker/rounds").json() == {"round": 1, "results": 2}
    overview = client.get("/api/checker").json()
    assert overview["configured"] and overview["error"] is None
    assert overview["board"]["cells"]["Acme"]["website"]["level"] == 3
    assert client.post("/api/checker/clock", json={"running": True, "round_minutes": 0}).status_code == 422
    kinds = {e.kind for e in db.query(AdminEvent).all()}
    assert {"checker.clock", "checker.round"} <= kinds


def test_bad_token_is_explained(client, fake_checker, monkeypatch):
    monkeypatch.setattr(settings, "CHECKER_TOKEN", "chk_wrong")
    answer = client.post("/api/checker/rounds")
    assert answer.status_code == 502 and "FORGERANGE_CHECKER_TOKEN" in answer.json()["detail"]
    # The overview never breaks the page.
    assert "FORGERANGE_CHECKER_TOKEN" in client.get("/api/checker").json()["error"]


def test_players_are_refused(client, school, auth_as, db):
    # Teachers run the checker as the white cell (range:operate); players never do.
    auth_as(make_user(db, RoleType.player, school["org"]))
    assert client.get("/api/checker").status_code == 403
