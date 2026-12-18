# dw-register: one-time codes, a box registering itself, red codes, the
# service checker's list, and what a student's box must NOT be able to do.

import pytest

from app.models.enums import RoleType
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.routes.self_register import MAX_FAILS, reset_fail_counts
from app.services.self_register import CODE_LETTERS, new_code, normalize_code

from .helpers import box, make_org, make_team, make_user


@pytest.fixture(autouse=True)
def _fresh_fail_counts():
    reset_fail_counts()
    yield
    reset_fail_counts()


def _team_code(client, team, **kw):
    res = client.post(f"/api/teams/{team.id}/enroll-codes", json=kw or {"uses": 2})
    assert res.status_code == 201, res.text
    return res.json()


def test_codes_are_easy_to_type_and_forgiving():
    code = new_code()
    assert len(code) == 14 and code.count("-") == 2
    assert all(ch in CODE_LETTERS for ch in code.replace("-", ""))
    assert normalize_code(code.lower().replace("-", " ")) == code


def test_box_registers_with_team_code(client, db):
    team = make_team(db, make_org(db), name="team3")
    made = _team_code(client, team)
    assert made["code"] and made["side"] == "blue" and made["uses_left"] == 2

    res = client.post("/api/enroll", json=box(made["code"].lower()))
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["asset_name"] == "team3-web01"
    assert out["created"] is True and out["zone"] == "seat" and out["team"] == "team3"
    assert out["marker"].startswith("dw-") and out["services"] == 2

    asset = db.query(RangeAsset).filter(RangeAsset.name == "team3-web01").one()
    assert asset.added_by == "self_register" and str(asset.mgmt_address) == "192.0.2.80"
    assert db.get(TeamAsset, asset.id).team_id == team.id

    # The code is never shown again, and a use was taken off.
    listed = client.get(f"/api/teams/{team.id}/enroll-codes").json()
    assert listed[0]["code"] is None and listed[0]["uses_left"] == 1

    # The checker's list: team x service x address, with the marker.
    services = [s for s in client.get("/api/range/services").json() if s["team_id"] == str(team.id)]
    assert [(s["service"], s["port"], s["address"]) for s in services] == [
        ("website", 80, "192.0.2.80"), ("website", 443, "192.0.2.80")]
    assert services[0]["marker"] == out["marker"]


def test_same_box_again_updates_not_duplicates(client, db):
    team = make_team(db, make_org(db))
    code = _team_code(client, team)["code"]
    first = box(code)
    client.post("/api/enroll", json=first)
    again = dict(first, addresses=[{"address": "192.0.2.81"}], services=[{"service": "dns", "port": 53, "proto": "udp"}])
    res = client.post("/api/enroll", json=again)
    assert res.status_code == 200, res.text
    assert res.json()["created"] is False
    rows = db.query(RangeAsset).filter(RangeAsset.added_by == "self_register",
                                       RangeAsset.name.like(f"{team.name}-web01%")).all()
    assert len(rows) == 1 and str(rows[0].mgmt_address) == "192.0.2.81"
    services = [s for s in client.get("/api/range/services").json() if s["team_id"] == str(team.id)]
    assert [(s["service"], s["proto"]) for s in services] == [("dns", "udp")]


def test_used_up_wrong_and_old_codes_say_the_same_thing(client, db):
    team = make_team(db, make_org(db))
    code = _team_code(client, team, uses=1)["code"]
    assert client.post("/api/enroll", json=box(code)).status_code == 200
    used = client.post("/api/enroll", json=box(code))
    wrong = client.post("/api/enroll", json=box("AAAA-AAAA-AAAA"))
    assert used.status_code == wrong.status_code == 403
    assert used.json()["detail"] == wrong.json()["detail"]


def test_too_many_wrong_codes_get_429(client):
    for _ in range(MAX_FAILS):
        assert client.post("/api/enroll", json=box("AAAA-AAAA-AAAA")).status_code == 403
    assert client.post("/api/enroll", json=box("AAAA-AAAA-AAAA")).status_code == 429


def test_box_cannot_take_over_a_device_someone_else_added(client, db):
    team = make_team(db, make_org(db))
    mirror = RangeAsset(name=f"mirror-{team.name}", kind="container", zone="grey",
                        mgmt_address="198.51.100.40", addresses=[], status="built")
    db.add(mirror)
    db.flush()
    code = _team_code(client, team)["code"]
    body = box(code, hostname=f"mirror-{team.name}", mgmt_address="198.51.100.40",
               addresses=[{"address": "198.51.100.40"}])
    res = client.post("/api/enroll", json=body)
    assert res.status_code == 200, res.text
    assert res.json()["asset_name"] != mirror.name
    db.refresh(mirror)
    assert mirror.zone == "grey" and mirror.added_by == "hand"
    assert db.get(TeamAsset, mirror.id) is None


def test_red_code_puts_box_in_red_zone_without_team(client, db):
    res = client.post("/api/range/enroll-codes/red", json={"uses": 1, "label": "kali"})
    assert res.status_code == 201, res.text
    out = client.post("/api/enroll", json=box(res.json()["code"], hostname="kali07", services=[])).json()
    assert out["zone"] == "red" and out["asset_name"] == "red-kali07"
    assert out["team"] is None and out["marker"] is None


def test_bad_box_data_is_refused(client, db):
    team = make_team(db, make_org(db))
    code = _team_code(client, team)["code"]
    assert client.post("/api/enroll", json=box(code, services=[{"service": "Web Site!", "port": 80}])).status_code == 422
    assert client.post("/api/enroll", json=box(code, kind="firewall")).status_code == 422
    assert client.post("/api/enroll", json=box(code, services=[{"service": "web", "port": 70000}])).status_code == 422


def test_only_the_teams_own_teacher_makes_codes(client, db, auth_as):
    org = make_org(db)
    team = make_team(db, org)
    teacher = make_user(db, RoleType.instructor, org)
    outsider = make_user(db, RoleType.instructor, make_org(db))
    player = make_user(db, RoleType.player, org)
    db.commit()

    auth_as(outsider)
    assert client.post(f"/api/teams/{team.id}/enroll-codes", json={}).status_code == 403
    auth_as(player)
    assert client.post(f"/api/teams/{team.id}/enroll-codes", json={}).status_code == 403
    assert client.post("/api/range/enroll-codes/red", json={}).status_code == 403
    assert client.get("/api/range/services").status_code == 403
    auth_as(teacher)
    made = client.post(f"/api/teams/{team.id}/enroll-codes", json={})
    assert made.status_code == 201, made.text
    # The teacher runs the white cell, so the range lists are theirs too.
    assert client.get("/api/range/services").status_code == 200
    assert client.delete(f"/api/range/enroll-codes/{made.json()['id']}").status_code == 204


def test_blue_box_re_registered_red_leaves_its_team(client, db):
    team = make_team(db, make_org(db))
    body = box(_team_code(client, team)["code"])
    first = client.post("/api/enroll", json=body).json()
    red = client.post("/api/range/enroll-codes/red", json={"uses": 1}).json()["code"]
    out = client.post("/api/enroll", json=dict(body, code=red)).json()
    assert out["created"] is False and out["zone"] == "red"
    asset = db.query(RangeAsset).filter(RangeAsset.name == first["asset_name"]).one()
    assert asset.zone == "red" and db.get(TeamAsset, asset.id) is None


# ------------------------------------------------------------ no code: team by address

def _seat_device(db, team, seat):
    from uuid import uuid4

    asset = RangeAsset(name=f"fp-{seat}-{uuid4().hex[:6]}", kind="firewall", zone="seat", role="Seat firewall",
                       seat_network=f"192.168.{seat}.0/24", status="built")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    db.flush()
    return asset


def _from(address):
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, client=(address, 50000))


def test_no_code_team_comes_from_the_company_network(db):
    team = make_team(db, make_org(db), name="team1")
    _seat_device(db, team, 105)
    # Through the team firewall's NAT the box comes from 192.168.105.x.
    res = _from("192.168.105.2").post("/api/enroll", json=box(""))
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["team"] == "team1" and out["side"] == "blue" and out["zone"] == "seat"
    assert out["marker"].startswith("dw-")
    asset = db.query(RangeAsset).filter(RangeAsset.name == out["asset_name"]).one()
    assert db.get(TeamAsset, asset.id).team_id == team.id
    assert "team by its address" in asset.notes

    # The code field can be left out altogether.
    body = box("")
    del body["code"]
    assert _from("192.168.105.2").post("/api/enroll", json=body).status_code == 200


def test_no_code_from_an_unknown_or_shared_network_is_refused(db):
    org = make_org(db)
    a, b = make_team(db, org), make_team(db, org)
    _seat_device(db, a, 201)
    _seat_device(db, b, 201)
    unknown = _from("192.168.99.2").post("/api/enroll", json=box(""))
    assert unknown.status_code == 403 and "no team has" in unknown.json()["detail"]
    shared = _from("192.168.201.2").post("/api/enroll", json=box(""))
    assert shared.status_code == 403 and "more than one team" in shared.json()["detail"]
    # Nothing was added, and no wrong-code strikes were counted.
    assert db.query(RangeAsset).filter(RangeAsset.added_by == "self_register").count() == 0
    for _ in range(MAX_FAILS + 1):
        assert _from("192.168.99.2").post("/api/enroll", json=box("")).status_code == 403


def test_a_code_still_wins_over_the_address(client, db):
    org = make_org(db)
    seat_team = make_team(db, org, name="seatteam")
    code_team = make_team(db, org, name="codeteam")
    _seat_device(db, seat_team, 107)
    code = _team_code(client, code_team)["code"]
    res = _from("192.168.107.2").post("/api/enroll", json=box(code))
    assert res.status_code == 200 and res.json()["team"] == "codeteam"
