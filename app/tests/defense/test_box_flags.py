"""The backup way for event flags: a registered box fetches its own, when the
flag helper can't write them or the box isn't on Proxmox at all."""

import os
import socket
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.objective import EventObjective, FlagHelper
from app.models.range_asset import RangeAsset
from app.services.self_register import make_code

from ..self_register.helpers import box
from .test_defense import checker, world  # noqa: F401  (fixtures)
from .test_flag_files import alerts, due, objective, server  # noqa: F401
from .test_objectives import game  # noqa: F401

pytestmark = pytest.mark.skipif(os.geteuid() != 0, reason="the boxes' files have to belong to root")


class Box:
    """A box that ran dw-register, and what its two files hold."""

    def __init__(self, game, db, team="Acme", **details):  # noqa: F811
        self.web = TestClient(app, base_url="https://testserver")
        self.db, self.files, self.token = db, {}, ""
        code, _ = make_code(db, side="blue", team_id=game.teams[team].id, hours=1, uses=5, label="", created_by=None)
        self.me = box(code, **details)
        answer = self.web.post("/api/enroll", json=self.me)
        assert answer.status_code == 200, answer.text
        self.name = answer.json()["asset_name"]

    def ask(self, token=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        return self.web.post("/api/box-key", headers=headers,
                             json={"machine_id": self.me["machine_id"], "hostname": self.me["hostname"]})

    def with_key(self):
        self.token = self.ask().json()["token"]
        return self

    def call(self, path, body, token=None):
        return self.web.post("/api/box-flags/" + path, json=body,
                             headers={"Authorization": "Bearer " + (token or self.token)})

    def visit(self):
        """One pass of dw-flags. Returns which places it was given."""
        work = self.call("work", {}).json()
        reports = []
        for f in work["flags"]:
            reports.append({"id": f["id"], "flag_id": f["flag_id"], "found": self.files.get(f["place"], "missing"),
                            "written": True})
            self.files[f["place"]] = f["value"]
        if reports:
            assert self.call("report", {"flags": reports}).status_code == 200
        self.db.expire_all()
        return [f["place"] for f in work["flags"]]


@pytest.fixture
def www(server, db):  # noqa: F811
    """The container on Acme's server, as dw-register on it would describe it. The
    pretend boxes all show this computer's machine-id and name."""
    with open("/etc/machine-id") as f:
        machine_id = f.read().strip()
    return Box(server.game, db, kind="container", machine_id=machine_id,
               hostname=socket.gethostname().split(".")[0][:63])


@pytest.fixture
def pi(game, db):  # noqa: F811
    return Box(game, db, kind="pi", hostname="weather").with_key()


def helper_gone(db, server):  # noqa: F811
    db.get(FlagHelper, server.id).last_seen = datetime.now(timezone.utc) - timedelta(minutes=5)
    db.flush()


# ------------------------------------------------------------ when the helper can't

def test_a_box_gets_nothing_while_the_helper_copes(server, www):  # noqa: F811
    www.with_key()
    server.game.start()
    server.flag()
    assert www.visit() == []                            # the helper hasn't been there yet: its turn
    server.visit()
    assert www.visit() == []
    now = objective(server)
    assert (now["box_state"], now["box_via"], now["box_key"]) == ("ok", "helper", "yes")


@pytest.mark.parametrize("trouble", ["silent", "no_agent"])
def test_the_box_takes_over_and_gives_back(server, www, db, trouble):  # noqa: F811
    www.with_key()
    server.game.start()
    first = server.flag(102)["flag"]
    server.visit()
    if trouble == "silent":
        helper_gone(db, server)
    else:
        (server.here / "noagent").touch()
        server.visit()
    www.files["root"] = first
    due(server)
    assert www.visit() == ["root"]
    now = objective(server)
    assert (now["box_state"], now["box_via"], now["helper_state"]) == ("ok", "box", trouble)
    assert now["flag"] == www.files["root"] != first
    assert alerts(server) == []
    assert server.game.result("eve", "Zeta", first) == ("captured", 50)      # one more round
    del www.files["root"]
    www.visit()
    assert alerts(server) == [("deleted", 1)] and www.files["root"] == now["flag"]

    server.file(102).write_text(now["flag"] + "\n")
    (server.here / "noagent").unlink(missing_ok=True)
    server.visit()
    now = objective(server)
    assert (now["box_state"], now["box_via"], now["helper_state"]) == ("ok", "helper", "")
    assert www.visit() == []


def test_a_box_that_stops_calling_too_shows_the_helpers_trouble(server, www, db):  # noqa: F811
    www.with_key()
    server.game.start()
    server.flag()
    server.visit()
    helper_gone(db, server)
    www.visit()
    db.query(EventObjective).update({"self_checked_at": datetime.now(timezone.utc) - timedelta(minutes=5)})
    db.flush()
    assert (objective(server)["box_state"], objective(server)["box_via"]) == ("silent", None)


# ------------------------------------------------------------ boxes that aren't on Proxmox

def test_a_pi_can_hold_flags_and_changes_them(game, pi, db):  # noqa: F811
    game.start()
    (listed,) = game.white("get", "/flag-servers").json()
    assert (listed["helper"], listed["boxes"][0]["name"], listed["boxes"][0]["vmid"]) == ("box", pi.name, None)
    made = game.flag(asset_id=listed["asset_id"], place="root", box=pi.name)
    assert (made["box_state"], made["path"]) == ("new", "/root/root.txt")
    assert pi.visit() == ["root"]
    now = game.white("get", "/objectives").json()[0]
    assert (now["box_state"], now["box_via"], now["flag"]) == ("ok", "box", pi.files["root"])
    game.result("eve", "Zeta", now["flag"])             # a capture brings the change forward
    row = db.get(EventObjective, now["id"])
    assert (row.rotate_at - datetime.now(timezone.utc)).total_seconds() <= 270
    row.rotate_at = datetime.now(timezone.utc)
    db.flush()
    pi.visit()
    assert game.white("get", "/objectives").json()[0]["flag"] == pi.files["root"] != now["flag"]

    again = {"kind": "flag", "question": "Root flag", "team_id": made["team_id"], "box": "x", "points": 1,
             "asset_id": listed["asset_id"], "place": "root"}
    assert game.white("post", "/objectives", **again).status_code == 409
    assert game.white("post", "/objectives", **{**again, "place": "user",
                                                "team_id": str(game.teams["Zeta"].id)}).status_code == 422


def test_a_box_that_can_not_write_says_why(game, pi):  # noqa: F811
    game.start()
    made = game.flag(asset_id=game.white("get", "/flag-servers").json()[0]["asset_id"], place="user")
    (flag,) = pi.call("work", {}).json()["flags"]
    pi.call("report", {"flags": [{"id": made["id"], "flag_id": flag["flag_id"], "problem": "failed",
                                  "detail": "disk full"}]})
    now = game.white("get", "/objectives").json()[0]
    assert (now["box_state"], now["box_detail"], now["box_via"]) == ("failed", "disk full", None)


def test_which_registered_boxes_are_offered(server, www, db):  # noqa: F811
    """On a team with a helper, only the ones the helper can't reach. Never without a key, never Kali."""
    Box(server.game, db, kind="pi", hostname="nokey")
    Box(server.game, db, kind="pi", hostname="ticker").with_key()
    kali = Box(server.game, db, kind="other", hostname="Kali-3")
    assert kali.ask().status_code == 403
    www.with_key()

    def offered():
        return [s["name"] for s in server.game.white("get", "/flag-servers").json() if s["helper"] == "box"]

    assert offered() == ["acme-ticker"]
    db.delete(db.get(FlagHelper, server.id))
    db.flush()
    assert offered() == sorted(["acme-ticker", www.name])


# ------------------------------------------------------------ the key

def test_a_new_key_ends_the_old_one(pi):
    old = pi.token
    new = pi.ask(old).json()["token"]
    assert pi.call("work", {}, old).status_code == 401
    assert pi.call("work", {}, new).status_code == 200


def test_a_player_without_root_can_not_get_the_boxs_key(server, www, db):  # noqa: F811
    """Everyone on a box can read its machine-id and name."""
    server.game.start()
    made = server.flag()
    server.visit()
    assert www.ask().status_code == 403                 # not even the first key
    assert "Allow a box key" in www.ask().json()["detail"]
    row, = server.game.white("get", "/objectives").json()
    assert row["box_key"] == "none"
    opened = server.game.white("post", f"/objectives/{made['id']}/box-key/reset")
    assert (opened.status_code, opened.json()["box_key"]) == (200, "open")
    www.with_key()                                      # the white cell let it, once
    assert server.game.white("get", "/objectives").json()[0]["box_key"] == "yes"
    assert www.ask().status_code == 403
    assert www.ask("wrong").status_code == 403
    assert www.ask(www.token).status_code == 200


def asset_id_of(db, registered):
    return db.query(RangeAsset.id).filter(RangeAsset.name == registered.name).scalar()


def test_another_teams_copy_can_not_take_a_box_that_holds_flags(server, www, db, client):  # noqa: F811
    www.with_key()
    server.game.start()
    server.flag()
    server.visit()
    code, _ = make_code(db, side="blue", team_id=server.game.teams["Zeta"].id, hours=1, uses=5, label="",
                        created_by=None)
    copy = {**www.me, "code": code}
    db.commit()
    assert client.post("/api/enroll", json=copy).status_code == 403
    db.query(EventObjective).delete()
    db.commit()
    assert client.post("/api/enroll", json=copy).status_code == 200


def test_keys_and_flags_only_over_https(pi, client):
    body = {"machine_id": uuid4().hex, "hostname": "x"}
    assert client.post("/api/box-key", json=body).status_code == 403
    assert client.post("/api/box-flags/work", json={}, headers={"Authorization": "Bearer " + pi.token}).status_code == 403
    assert pi.web.post("/api/box-key", json=body).status_code == 403       # never registered
    assert pi.call("work", {}, "nope").status_code == 401


def test_a_box_that_never_registered_can_not_be_let_in(server):  # noqa: F811
    server.game.start()
    made = server.flag()
    server.visit()
    assert server.game.white("get", "/objectives").json()[0]["box_key"] == "unregistered"
    assert server.game.white("post", f"/objectives/{made['id']}/box-key/reset").status_code == 409


def test_a_first_key_in_the_event_lets_the_box_take_over(server, www, db):  # noqa: F811
    """dw-register came after the flags, and then the helper stopped."""
    server.game.start()
    made = server.flag()
    server.visit()
    assert server.game.white("post", f"/objectives/{made['id']}/box-key/reset").status_code == 200
    www.with_key()
    helper_gone(db, server)
    assert len(www.visit()) == 1
    assert server.game.white("get", "/objectives").json()[0]["box_via"] == "box"


def test_a_box_with_a_full_name_is_the_same_box():
    from types import SimpleNamespace as Seen
    from app.services.self_register import box_ref
    assert box_ref(Seen(machine_id="ab12", hostname="www.acme.lab")) == box_ref(Seen(machine_id="ab12", hostname="www"))
