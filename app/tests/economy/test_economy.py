# The ClassCoin economy: one player list, one wallet, one-click sign-in.

import pytest

from app.models.economy import EconomyResource
from app.models.enums import RoleType
from app.services import economy

from .helpers import FakeServers, connection, make_org, make_user


@pytest.fixture
def servers(monkeypatch):
    fake = FakeServers("classcoin", "electricity")
    monkeypatch.setattr(economy, "call", fake)
    monkeypatch.setattr(economy, "DELAY_SECONDS", 3600)   # nothing goes out by itself in a test
    yield fake
    economy.cancel_pending()


@pytest.fixture
def school(db, client, auth_as, servers):
    """A connected organization with a teacher and two players."""
    org = make_org(db)
    teacher = make_user(db, org, role=RoleType.instructor)
    neo, trinity = make_user(db, org, "neo-t"), make_user(db, org, "trinity-t")
    auth_as(teacher)
    reply = client.put("/api/economy/connection", json={"connection": connection("classcoin", "electricity")})
    assert reply.status_code == 200, reply.text
    return {"org": org, "teacher": teacher, "neo": neo, "trinity": trinity, "answer": reply}


def resource(db, org, name):
    return db.query(EconomyResource).filter_by(org_id=org.id, name=name).one()


def test_connecting_sends_the_players_and_never_shows_a_token(school, servers, db):
    body = school["answer"].json()
    assert [r["label"] for r in body["resources"]] == ["Classcoin", "Electricity"]
    assert body["players"] == 2
    assert set(servers.players["electricity"]) == {"neo-t", "trinity-t"}   # not the teacher
    assert "secret-token" not in school["answer"].text
    assert "secret-token" not in resource(db, school["org"], "electricity").token_encrypted


def test_a_bad_file_changes_nothing(school, client, db):
    good = connection("water")
    for bad in ({}, {**good, "version": 2}, {**good, "ca": "nope"}, {**good, "resources": []},
                {**good, "resources": [{**good["resources"][0], "url": "http://water.lab:8080"}]},
                {**good, "resources": [{**good["resources"][0], "url": "https://x.lab:8443/a?b"}]},
                {**good, "resources": [{**good["resources"][0], "token": ""}]}):
        assert client.put("/api/economy/connection", json={"connection": bad}).status_code == 422
    assert len(economy.resources_of(db, school["org"].id)) == 2


def test_loading_a_new_file_replaces_the_list(school, client, db, servers):
    servers.players["water"] = {}
    old_id = resource(db, school["org"], "electricity").id
    client.put("/api/economy/connection", json={"connection": connection("electricity", "water")})
    rows = economy.resources_of(db, school["org"].id)
    assert [r.name for r in rows] == ["electricity", "water"]
    assert rows[0].id == old_id


def test_a_wallet_linked_once_reaches_every_resource(school, servers, db):
    org = school["org"]
    servers.players["electricity"]["neo-t"] = "cc" + "1" * 40
    economy.sync_players(db, org.id)
    assert school["neo"].wallet_address == "cc" + "1" * 40
    assert servers.players["classcoin"]["neo-t"] == "cc" + "1" * 40


def test_a_new_wallet_wins_even_if_a_server_was_down(school, servers, db):
    org, old, new = school["org"], "cc" + "1" * 40, "cc" + "2" * 40
    servers.players["electricity"]["neo-t"] = old
    economy.sync_players(db, org.id)
    servers.players["electricity"]["neo-t"] = new
    servers.down.add("classcoin")
    economy.sync_players(db, org.id)
    assert school["neo"].wallet_address == new
    assert resource(db, org, "classcoin").last_sync["error"] == "it is not answering"
    servers.down.clear()   # it comes back and still has the old address
    economy.sync_players(db, org.id)
    assert school["neo"].wallet_address == new
    assert servers.players["classcoin"]["neo-t"] == new


def test_a_rebuilt_empty_server_gets_everything_back(school, servers, db):
    servers.players["electricity"]["neo-t"] = "cc" + "1" * 40
    economy.sync_players(db, school["org"].id)
    servers.players["electricity"] = {}
    economy.sync_players(db, school["org"].id)
    assert servers.players["electricity"] == {"neo-t": "cc" + "1" * 40, "trinity-t": ""}


def test_handles_that_do_not_fit_and_removed_players_are_shown(school, servers, db):
    org = school["org"]
    make_user(db, org, "dot.dash-t")
    make_user(db, org, "NEO-T")
    db.delete(school["trinity"])
    db.flush()
    economy.sync_players(db, org.id)
    said = resource(db, org, "classcoin").last_sync
    assert [s["alias"] for s in said["skipped"]] == ["dot.dash-t"]
    assert said["same_handle"] == ["NEO-T"]
    assert said["not_in_list"] == ["trinity-t"]      # still there: it may own coins


def test_a_player_opens_a_resource_signed_in(school, client, auth_as, db):
    row = resource(db, school["org"], "electricity")
    auth_as(school["neo"])
    assert [r["name"] for r in client.get("/api/economy").json()["resources"]] == ["classcoin", "electricity"]
    reply = client.post(f"/api/economy/resources/{row.id}/open")
    assert reply.json() == {"url": "https://electricity.lab:8443/enter/abc123"}


def test_a_player_made_seconds_ago_can_open(school, client, auth_as, db):
    row = resource(db, school["org"], "electricity")
    auth_as(make_user(db, school["org"], "late-t"))
    assert client.post(f"/api/economy/resources/{row.id}/open").status_code == 200


def test_capitals_never_sign_in_as_another_player(school, client, auth_as, db, servers):
    row = resource(db, school["org"], "electricity")
    auth_as(make_user(db, school["org"], "NEO-T"))
    servers.calls.clear()
    assert client.post(f"/api/economy/resources/{row.id}/open").status_code == 409
    assert servers.calls == []


def test_a_teacher_gets_the_public_page(school, client, db):
    row = resource(db, school["org"], "electricity")
    assert client.post(f"/api/economy/resources/{row.id}/open").json()["url"] == "https://electricity.lab:8443/"


def test_players_and_other_schools_are_kept_out(school, client, auth_as, db):
    row = resource(db, school["org"], "electricity")
    auth_as(school["neo"])
    assert client.get("/api/economy/admin").status_code == 403
    assert client.post("/api/economy/sync").status_code == 403
    assert client.put("/api/economy/connection", json={"connection": connection("water")}).status_code == 403
    assert client.delete("/api/economy/connection").status_code == 403
    assert client.post(f"/api/economy/resources/{row.id}/rigs", json={"rig_id": "miner1"}).status_code == 403
    other = make_org(db)
    auth_as(make_user(db, other, role=RoleType.instructor))
    assert client.get("/api/economy/admin").json()["resources"] == []
    assert client.get("/api/economy/admin", params={"org_id": str(school["org"].id)}).status_code == 403
    assert client.post(f"/api/economy/resources/{row.id}/rigs", json={"rig_id": "miner1"}).status_code == 404
    auth_as(make_user(db, other))
    assert client.get("/api/economy").json()["resources"] == []
    assert client.post(f"/api/economy/resources/{row.id}/open").status_code == 404


def test_add_a_pi(school, client, db):
    row = resource(db, school["org"], "electricity")
    path = f"/api/economy/resources/{row.id}/rigs"
    assert client.post(path, json={"rig_id": "Miner5"}).json()["command"].startswith("curl -fsS http://electricity.lab")
    assert client.post(path, json={"rig_id": "x; reboot"}).status_code == 422


def test_a_roster_change_schedules_a_send(school, client, auth_as, db):
    auth_as(make_user(db, school["org"], role=RoleType.admin))
    economy.cancel_pending()
    client.post("/api/users/roster", json={"csv": "alias\nnew-in-class-t\n", "apply": True})
    assert school["org"].id in economy._timers


def test_a_token_that_can_not_be_read_is_explained(db, school, monkeypatch):
    monkeypatch.undo()   # the real call(): it must fail before any request goes out
    row = resource(db, school["org"], "electricity")
    row.token_encrypted = "garbage"
    with pytest.raises(economy.EconomyError, match="load forgerange.json again"):
        economy.call(row, "GET", "/module/v1/status")
