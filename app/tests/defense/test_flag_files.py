"""The flag helper: what it writes on a box, and what ForgeRange makes of its reports.

The real helper program runs here, against made-up pct, qm and pvesh commands
that keep each box in a folder.
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.models.defense import EventDefense
from app.models.objective import EventObjective, EventObjectiveFlag, FlagHelper
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.services import flag_files as svc

from .test_defense import checker, world  # noqa: F401  (fixtures)
from .test_objectives import game  # noqa: F401

pytestmark = pytest.mark.skipif(os.geteuid() != 0, reason="the boxes' files have to belong to root")

FAKE_PVESH = '#!/bin/sh\ncat "$BOXES/guests.json"\n'
# Runs the script with every path moved into the box's folder.
FAKE_PCT = r"""#!/bin/sh
box="$BOXES/$2"; shift 5
sed "s# /# $box/#" | /bin/sh -c "$1"
[ -e "$BOXES/exit129" ] && exit 129; exit 0
"""
FAKE_QM = r"""#!/bin/sh
if [ "$1" = agent ]; then [ ! -e "$BOXES/noagent" ]; exit; fi
box="$BOXES/$3"
for last; do :; done
out=$(sed "s# /# $box/#" | /bin/sh -c "$last" | base64 -w0)
python3 -c 'import base64,json,sys; print(json.dumps({"exitcode":0,"exited":1,"out-data":base64.b64decode(sys.argv[1]).decode()}))' "$out"
"""


def load_helper():
    path = str(svc.FILES / "dw-flag-helper")
    loader = importlib.machinery.SourceFileLoader("dw_flag_helper", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("dw_flag_helper", loader))
    loader.exec_module(module)
    return module


@pytest.fixture
def server(game, client, db, tmp_path, monkeypatch):  # noqa: F811
    """Acme's Proxmox server with a container (101), a VM (102) and a Kali box (103), and its helper."""
    asset = RangeAsset(name=f"pve-{uuid4().hex[:6]}", kind="hypervisor", zone="seat", mgmt_address="192.0.2.5")
    db.add(asset)
    db.flush()
    db.add(TeamAsset(asset_id=asset.id, team_id=game.teams["Acme"].id))
    token = svc.new_token(db, asset.id)

    commands, boxes = tmp_path / "bin", tmp_path / "boxes"
    commands.mkdir()
    for name, text in (("pvesh", FAKE_PVESH), ("pct", FAKE_PCT), ("qm", FAKE_QM)):
        (commands / name).write_text(text)
        (commands / name).chmod(0o755)
    guests = [{"vmid": 101, "type": "lxc", "name": "www", "status": "running", "pool": "team"},
              {"vmid": 102, "type": "qemu", "name": "files", "status": "running", "pool": "range"},
              {"vmid": 103, "type": "qemu", "name": "My-KALI", "status": "running", "pool": "team"},
              {"vmid": 104, "type": "qemu", "name": "ubuntu", "status": "stopped", "template": 1}]
    for g in guests:
        (boxes / str(g["vmid"]) / "root").mkdir(parents=True)
        (boxes / str(g["vmid"]) / "var").mkdir()
    monkeypatch.setenv("PATH", f"{commands}:{os.environ['PATH']}")
    monkeypatch.setenv("BOXES", str(boxes))
    program = load_helper()

    class Server:
        id = asset.id
        here = boxes

        def __init__(self):
            self.save(guests)

        def save(self, rows):
            self.guests = rows
            (boxes / "guests.json").write_text(json.dumps(rows))

        def visit(self):
            """One pass of the real helper program, talking to the real routes."""
            class Link:
                def post(self, path, body):
                    answer = client.post("/api/flag-helper/" + path, json=body,
                                         headers={"Authorization": "Bearer " + token})
                    assert answer.status_code == 200, answer.text
                    return answer.json()
            program.one_pass(Link())
            db.expire_all()

        def file(self, vmid=101, place="root"):
            return boxes / str(vmid) / svc.PLACES[place][0].lstrip("/")

        def flag(self, vmid=101, place="root", **extra):
            return game.flag(asset_id=str(asset.id), vmid=vmid, place=place, **extra)

    s = Server()
    s.game, s.db, s.token, s.program = game, db, token, program
    s.visit()
    return s


def objective(server):
    return server.game.white("get", "/objectives").json()[0]


def alerts(server):
    return [(a["kind"], a["times"]) for a in server.game.white("get", "/flag-alerts").json()]


def due(server):
    """The flag's time has come."""
    server.db.query(EventObjective).update({"rotate_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    server.db.flush()


# ------------------------------------------------------------ onto the box

@pytest.mark.parametrize("vmid", [101, 102])
def test_writes_both_flags_with_the_right_owner_and_rights(server, vmid):
    server.game.start()
    root, user = server.flag(vmid), server.flag(vmid, "user", question="User flag")
    assert root["box_state"] == "new" and root["path"] == "/root/root.txt"
    server.visit()
    assert server.file(vmid).read_text().strip() == root["flag"]
    assert server.file(vmid).stat().st_mode & 0o777 == 0o600
    assert server.file(vmid, "user").read_text().strip() == user["flag"]
    assert server.file(vmid, "user").stat().st_mode & 0o777 == 0o644
    # www-data must be able to get to it, and only root to change it.
    assert server.file(vmid, "user").parent.stat().st_mode & 0o777 == 0o755
    assert {o["box_state"] for o in server.game.white("get", "/objectives").json()} == {"ok"}
    server.visit()
    assert alerts(server) == []


def test_exit_code_129_after_the_work_is_done_is_no_problem(server):
    (server.here / "exit129").touch()
    server.game.start()
    server.flag()
    server.visit()
    assert objective(server)["box_state"] == "ok"


def test_a_link_in_the_flags_place_is_replaced_not_followed(server):
    target = server.here / "precious"
    target.write_text("keep me")
    server.game.start()
    server.file().symlink_to(target)
    flag = server.flag()["flag"]
    server.visit()
    assert target.read_text() == "keep me"
    assert not server.file().is_symlink() and server.file().read_text().strip() == flag


def test_a_pipe_in_the_flags_place_does_not_hang_the_helper(server):
    server.game.start()
    os.mkfifo(server.file())
    flag = server.flag()["flag"]
    server.visit()
    assert server.file().is_file()
    assert server.file().read_text().strip() == flag


def test_the_helper_only_writes_what_looks_like_a_flag(server):
    rows = [{"id": "a", "flag_id": "b", "path": path, "mode": mode, "value": value}
            for path, mode, value in (("/etc/passwd", "600", "DW{0123456789abcdef}"),
                                      ("/root/../etc/x.txt", "600", "DW{0123456789abcdef}"),
                                      ("/root/root.txt", "777", "DW{0123456789abcdef}"),
                                      ("/root/root.txt", "600", "$(reboot)"))]
    for row in rows:
        (answer,) = server.program.on_box({**server.guests[0], "kind": "lxc"}, [row])
        assert answer["problem"] == "failed"
    assert not server.file().exists()


# ------------------------------------------------------------ problems keep the old flag good

def test_a_box_that_is_off_says_so_and_costs_red_nothing(server):
    server.game.start()
    first = server.flag()["flag"]
    server.visit()
    due(server)
    server.save([{**server.guests[0], "status": "stopped"}, *server.guests[1:]])
    server.visit()
    now = objective(server)
    assert (now["box_state"], now["next_flag_waiting"], now["flag"]) == ("off", True, first)
    due(server)
    server.visit()                                      # doesn't pile up new ones
    assert server.db.query(EventObjectiveFlag).filter(EventObjectiveFlag.objective_id == now["id"]).count() == 2
    assert server.game.result("eve", "Zeta", first) == ("captured", 50)


def test_a_vm_without_its_agent_and_a_deleted_box(server):
    server.game.start()
    server.flag(102)
    (server.here / "noagent").touch()
    server.visit()
    assert objective(server)["box_state"] == "no_agent"
    server.save(server.guests[:1])
    server.visit()
    assert objective(server)["box_state"] == "gone"


def test_a_helper_that_stopped_calling_shows_as_silent(server):
    server.game.start()
    server.flag()
    server.visit()
    server.db.get(FlagHelper, server.id).last_seen = datetime.now(timezone.utc) - timedelta(minutes=5)
    server.db.flush()
    assert objective(server)["box_state"] == "silent"
    assert server.game.white("get", "/flag-servers").json()[0]["helper"] == "silent"


# ------------------------------------------------------------ changing the flag

def test_a_due_flag_changes_and_the_old_one_counts_one_more_round(server):
    server.game.start()
    first = server.flag()["flag"]
    server.visit()
    row = server.db.query(EventObjective).one_or_none() or server.db.get(EventObjective, objective(server)["id"])
    minutes = (row.rotate_at - datetime.now(timezone.utc)).total_seconds() / 60
    assert 2.4 < minutes <= 5                           # rounds are 5 minutes here
    due(server)
    server.visit()
    second = objective(server)["flag"]
    assert second != first and server.file().read_text().strip() == second
    assert alerts(server) == []                         # its own change is no alarm
    assert server.game.result("eve", "Zeta", first) == ("captured", 50)
    server.db.query(EventObjectiveFlag).filter(EventObjectiveFlag.value == first).update(
        {"good_until": datetime.now(timezone.utc)})
    assert server.game.result("yan", "Yaks", first) == ("expired", 0)
    assert server.game.result("yan", "Yaks", second) == ("captured", 37.5)


def test_a_capture_brings_the_change_forward_but_not_at_once(server):
    server.game.start(round_minutes=60)
    flag = server.flag()["flag"]
    server.visit()
    server.game.result("eve", "Zeta", flag)
    row = server.db.get(EventObjective, objective(server)["id"])
    wait = (row.rotate_at - datetime.now(timezone.utc)).total_seconds()
    assert 25 < wait <= 270
    server.visit()
    assert objective(server)["flag"] == flag


def test_no_new_flags_before_the_start_or_during_a_pause(server):
    server.game.start()
    defense = server.db.get(EventDefense, server.game.event_id)
    defense.state = "setup"
    flag = server.flag()["flag"]
    server.visit()
    assert server.db.get(EventObjective, objective(server)["id"]).rotate_at is None
    defense = server.db.get(EventDefense, server.game.event_id)
    defense.state = "running"
    server.visit()
    assert server.game.white("post", "/pause").status_code == 200
    due(server)
    server.file().unlink()
    server.visit()
    assert objective(server)["flag"] == flag and server.file().exists()
    assert alerts(server) == [("deleted", 1)]


def test_new_flag_by_hand_goes_through_the_helper(server):
    server.game.start()
    made = server.flag()
    server.visit()
    now = server.game.white("post", f"/objectives/{made['id']}/new-flag").json()
    assert now["flag"] == made["flag"] and now["next_flag_waiting"]
    server.visit()
    assert objective(server)["flag"] != made["flag"]


# ------------------------------------------------------------ someone touched it

def test_deleted_changed_old_and_opened_flags_are_put_back_with_an_alert(server):
    server.game.start()
    first = server.flag()["flag"]
    server.visit()
    server.file().unlink()
    server.visit()
    server.file().unlink()
    server.visit()
    assert alerts(server) == [("deleted", 2)]
    due(server)
    server.visit()
    now = objective(server)["flag"]
    for text, kind in (("DW{ffffffffffffffff}\n", "changed"), (first + "\n", "old")):
        server.file().write_text(text)
        server.visit()
        assert alerts(server)[0] == (kind, 1)
        assert server.file().read_text().strip() == now
    server.file().chmod(0o644)
    server.visit()
    assert alerts(server)[0] == ("rights", 1) and server.file().stat().st_mode & 0o777 == 0o600


def test_a_flag_it_can_not_write_is_reported(server):
    server.game.start()
    server.file().mkdir()                               # a folder where the file should be
    server.flag()
    server.visit()
    assert objective(server)["box_state"] == "failed"
    shutil.rmtree(server.file())
    server.visit()
    assert objective(server)["box_state"] == "ok"


# ------------------------------------------------------------ who may do what

def test_only_boxes_of_that_team_and_never_kali(server):
    server.game.start()
    listed = server.game.white("get", "/flag-servers").json()
    assert [(b["name"], b["hidden"]) for b in listed[0]["boxes"]] == [("www", False), ("files", True)]

    def refuse(**change):
        body = {"kind": "flag", "question": "Root flag", "team_id": str(server.game.teams["Acme"].id), "box": "x",
                "points": 1, "asset_id": str(server.id), "vmid": 101, "place": "root", **change}
        return server.game.white("post", "/objectives", **body).status_code

    assert refuse(vmid=103) == refuse(vmid=104) == refuse(vmid=999) == 422
    assert refuse(team_id=str(server.game.teams["Zeta"].id)) == refuse(team_id=None) == 422
    assert refuse(place=None) == 422
    assert refuse() == 201
    assert refuse() == 409


def test_the_helpers_calls_need_its_key(server, client):
    for headers in ({}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic " + server.token}):
        assert client.post("/api/flag-helper/work", json={"version": 1, "guests": []}, headers=headers).status_code == 401


def test_one_server_can_not_report_for_another(server, client, db):
    server.game.start()
    made = server.flag()
    other = RangeAsset(name="pve-other", kind="hypervisor", zone="seat")
    db.add(other)
    db.flush()
    token = svc.new_token(db, other.id)
    flag = db.query(EventObjectiveFlag).filter(EventObjectiveFlag.objective_id == made["id"]).one()
    body = {"flags": [{"id": made["id"], "flag_id": str(flag.id), "found": "missing", "written": True}]}
    auth = {"Authorization": "Bearer " + token}
    assert client.post("/api/flag-helper/report", json=body, headers=auth).status_code == 200
    assert client.post("/api/flag-helper/work", json={"version": 1, "guests": []}, headers=auth).json()["flags"] == []
    assert objective(server)["box_state"] == "new"
