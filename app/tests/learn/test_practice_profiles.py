"""Solve profiles for Practice runs: the worker asks the (fake) lab sensor
for a finished run's flows, alerts and capture, and the student and the
teacher see what it saw. Profiles never touch the score.

The sensor's answers replay real dw-sensor output (fixtures/sensor/, see
test_solve_profile.py)."""

import base64
import json
import os
import struct
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest

from app.models.practice import LearningStatement, PracticeRun
from app.models.solve_profile import SolveProfile
from runtime.practice_profiles import SETTLE_S, ProfileKeeper
from runtime.practice_sensor import SENSOR_VMID, card_settings, ensure_sensor, sensor_mac
from runtime.practice_worker import PracticeWorker

from .test_practice_runs import T0, Clock, FakePve, Shared, make_lab, make_node, play
from .helpers import make_org, make_user
from app.models.enums import RoleType
from app.models.proxmox_node import ProxmoxNode

FIXTURES = Path(__file__).parent / "fixtures" / "sensor"
RECORDED_AT = 1797863193.0     # when the fixture traffic happened (sensor clock)
DRIFT = 30.0                   # the fake sensor's clock runs 30 s ahead of ForgeRange


def recorded(name: str) -> list[dict]:
    with open(FIXTURES / name) as f:
        return [json.loads(line) for line in f if line.strip()]


def tiny_pcap() -> bytes:
    frame = b"\x00" * 60
    return struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1) + struct.pack("<IIII", 1, 0, 60, 60) + frame


class FakeSensor:
    """Stands in for SensorReader: answers like dw-sensor, in its own (drifting) clock."""

    def __init__(self, clock, events_by_iface, fail: bool = False):
        self.clock = clock
        self.events_by_iface = events_by_iface
        self.fail = fail
        self.asked: list[tuple] = []
        self.cleaned: list[str] = []

    def status(self):
        if self.fail:
            from runtime.practice_sensor import SensorError
            raise SensorError("dw-sensor status failed: agent not running")
        return {"ok": True, "now": self.clock().timestamp() + DRIFT, "rules": 48000, "suricata": True}

    def _shift(self, iface, since):
        # Put the recorded traffic 60 s into the run, in the sensor's clock.
        events = [dict(e) for e in self.events_by_iface.get(iface, [])]
        for e in events:
            for key in ("start", "end", "ts"):
                if key in e:
                    e[key] = e[key] - RECORDED_AT + since + 5 + 60
        return events

    def events(self, iface, since, until, name):
        self.asked.append(("events", iface, since, until, name))
        return self._shift(iface, since), {"ok": True}

    def capture(self, iface, since, until, name, max_mb=50):
        self.asked.append(("capture", iface, since, until, name))
        return (tiny_pcap() if self.events_by_iface.get(iface) else tiny_pcap()[:24]), {"truncated": False}

    def clean(self, name):
        self.cleaned.append(name)


class SensorPve(FakePve):
    """FakePve with a running sensor VM 8999."""

    def __init__(self, with_sensor=True, **kw):
        super().__init__(**kw)
        if with_sensor:
            self.vms[SENSOR_VMID] = {"vmid": SENSOR_VMID, "name": "practice-sensor-live", "template": 0,
                                     "status": "running", "tags": "dw-mirror"}

    def update_vm_config(self, vmid, *, node_hostname=None, wait_after_s=0.0, **kwargs):
        self.config.setdefault(vmid, {}).update(kwargs)


@pytest.fixture
def lab_world(db, auth_as, tmp_path):
    db.query(ProxmoxNode).update({ProxmoxNode.practice_labs: False})
    db.query(PracticeRun).filter(PracticeRun.state.in_(("queued", "starting", "running", "stopping"))).update(
        {PracticeRun.state: "stopped"}, synchronize_session=False)
    org = make_org(db)
    student = make_user(db, RoleType.player, org)
    auth_as(student)
    clock = Clock()
    pves: dict = {}
    sensors: dict = {}
    state = {"with_sensor": True, "fail": False,
             "events": {"lab1001": recorded("scan-and-web.jsonl"), "lab1002": recorded("one-web-request.jsonl")}}

    def pve_for(node_id):
        return pves.setdefault(node_id, SensorPve(with_sensor=state["with_sensor"]))

    def reader_for(pve, host):
        return sensors.setdefault(id(pve), FakeSensor(clock, state["events"], fail=state["fail"]))

    keeper = ProfileKeeper(session_factory=Shared(db), pve_factory=pve_for, now=clock,
                           reader_factory=reader_for, captures=str(tmp_path / "captures"))
    worker = PracticeWorker(session_factory=Shared(db), pve_factory=pve_for, now=clock, threads=1, profiles=keeper)
    return {"org": org, "student": student, "clock": clock, "worker": worker, "sensors": sensors,
            "state": state, "tmp": tmp_path, "pves": pves}


def play_and_stop(client, db, w, pack, minutes=20, answers=None):
    run = play(client, pack).json()
    w["worker"].run_once(wait=True)
    stored = db.get(PracticeRun, UUID(run["id"]))
    assert stored.state == "running"
    if answers is not None:
        stored.answers = answers
        db.flush()
    w["clock"].now = w["clock"].now + timedelta(minutes=minutes)
    client.post(f"/api/practice/runs/{run['id']}/stop")
    w["worker"].run_once(wait=True)
    return db.get(PracticeRun, stored.id)


def profile_row(db, run):
    return db.query(SolveProfile).filter(SolveProfile.subject_id == run.id).one()


def test_a_finished_run_gets_its_profile_after_the_flows_settle(client, db, lab_world):
    w = lab_world
    make_node(db)
    pack = make_lab(db)
    right = {"questions": {"q": {"correct": True, "tries": 1, "points": 5,
                                 "at": (T0 + timedelta(minutes=10)).isoformat()}}, "hints": {}}
    run = play_and_stop(client, db, w, pack, answers=right)
    assert run.state == "stopped" and run.bridge == "vmbr1001"
    profile = profile_row(db, run)
    assert profile.state == "waiting" and profile.iface == "lab1001"
    assert profile.window_start == run.ready_at and profile.window_end == run.stopped_at

    # Not yet: Suricata writes a flow up to a minute after it ends.
    assert client.get(f"/api/practice/runs/{run.id}/profile").json()["state"] == "waiting"
    w["worker"].run_once(wait=True)
    assert profile_row(db, run).state == "waiting"

    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    profile = profile_row(db, run)
    assert profile.state == "done", profile.error
    d = profile.descriptors
    assert d["flow_count"] == 201 and d["ports_touched"] == 200 and d["alert_count"] == 2
    # The sensor's 30 s drift is taken out: the first packet is 60 s (+5 s pad) after the window opened.
    assert d["first_packet_s"] == pytest.approx(60.8, abs=0.5)
    assert d["rules_loaded"] == 48000 and d["answers_right"] == 1
    assert profile.contradiction is False

    # The sensor was asked for this run's card only, in its own clock, and its files were cleaned up.
    sensor = next(iter(w["sensors"].values()))
    kinds = [(a[0], a[1]) for a in sensor.asked]
    assert kinds == [("events", "lab1001"), ("capture", "lab1001")]
    since = sensor.asked[0][2]
    assert since == pytest.approx(run.ready_at.timestamp() + DRIFT - 5, abs=0.01)
    assert sensor.cleaned == ["run-" + str(run.id).replace("-", "")]

    # The score is untouched; an "observed" statement carries the profile for research.
    assert db.get(PracticeRun, run.id).score == run.score
    observed = (db.query(LearningStatement)
                .filter(LearningStatement.practice_run_id == run.id, LearningStatement.verb.like("%observed")).one())
    assert observed.result["extensions"]["https://forgerange.com/xapi/extensions/flow_count"] == 201
    assert observed.context["source"] == "lab-sensor"

    # The student sees the profile and can download the capture, but not the contradiction flag.
    view = client.get(f"/api/practice/runs/{run.id}/profile").json()
    assert view["state"] == "done" and view["descriptors"]["alert_count"] == 2 and view["has_capture"]
    assert "contradiction" not in view and "error" not in view
    pcap = client.get(f"/api/practice/runs/{run.id}/capture.pcap")
    assert pcap.status_code == 200 and pcap.content == tiny_pcap()
    assert pcap.headers["content-type"] == "application/vnd.tcpdump.pcap"


def test_two_runs_on_one_server_read_their_own_cards(client, db, lab_world, auth_as):
    """Both labs use 10.13.13.10/.50; the card (bridge) is what keeps them apart."""
    w = lab_world
    make_node(db)
    pack = make_lab(db)
    first = play(client, pack).json()
    other = make_user(db, RoleType.player, w["org"])
    auth_as(other)
    second = play(client, pack).json()
    w["worker"].run_once(wait=True)
    runs = [db.get(PracticeRun, UUID(r["id"])) for r in (first, second)]
    assert sorted(r.bridge for r in runs) == ["vmbr1001", "vmbr1002"]
    w["clock"].now = w["clock"].now + timedelta(minutes=15)
    client.post(f"/api/practice/runs/{second['id']}/stop")
    auth_as(w["student"])
    client.post(f"/api/practice/runs/{first['id']}/stop")
    w["worker"].run_once(wait=True)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    by_card = {profile_row(db, r).iface: profile_row(db, r) for r in runs}
    assert sorted(by_card) == ["lab1001", "lab1002"]
    assert by_card["lab1001"].descriptors["flow_count"] == 201
    assert by_card["lab1002"].descriptors["flow_count"] == 1
    # A student never reads another student's profile.
    assert client.get(f"/api/practice/runs/{second['id']}/profile").status_code == 404


def test_a_right_answer_with_no_traffic_is_flagged_for_the_teacher_only(client, db, lab_world):
    w = lab_world
    w["state"]["events"] = {}
    make_node(db)
    pack = make_lab(db)
    right = {"questions": {"q": {"correct": True, "tries": 1, "points": 5, "at": T0.isoformat()}}, "hints": {}}
    run = play_and_stop(client, db, w, pack, answers=right)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    profile = profile_row(db, run)
    assert profile.state == "done" and profile.contradiction is True
    assert profile.capture_path is None            # nothing captured, nothing kept
    assert "contradiction" not in client.get(f"/api/practice/runs/{run.id}/profile").json()
    assert client.get(f"/api/practice/runs/{run.id}/capture.pcap").status_code == 404


def test_teachers_see_the_profile_in_the_log(client, db, lab_world, auth_as):
    w = lab_world
    w["state"]["events"] = {}
    make_node(db)
    pack = make_lab(db)
    right = {"questions": {"q": {"correct": True, "tries": 1, "points": 5, "at": T0.isoformat()}}, "hints": {}}
    run = play_and_stop(client, db, w, pack, answers=right)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    teacher = make_user(db, RoleType.instructor, w["org"])
    auth_as(teacher)
    view = client.get(f"/api/operations/labs/{run.id}/profile")
    assert view.status_code == 200 and view.json()["contradiction"] is True
    log = client.get("/api/operations/log", params={"days": 400}).json()
    lines = log["lines"] if isinstance(log, dict) else log
    line = next(item for item in lines if item.get("run_id") == str(run.id))
    assert "right answer with no traffic" in line["detail"]


def test_a_server_without_a_sensor_says_so(client, db, lab_world):
    w = lab_world
    w["state"]["with_sensor"] = False
    make_node(db)
    pack = make_lab(db)
    run = play_and_stop(client, db, w, pack)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    view = client.get(f"/api/practice/runs/{run.id}/profile").json()
    assert view["state"] == "no_sensor" and "no lab sensor" in view["note"]


def test_a_sensor_that_does_not_answer_is_tried_again_then_given_up(client, db, lab_world):
    w = lab_world
    w["state"]["fail"] = True
    make_node(db)
    pack = make_lab(db)
    run = play_and_stop(client, db, w, pack)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    for _ in range(4):
        w["worker"].run_once(wait=True)
    profile = profile_row(db, run)
    assert profile.state == "waiting" and profile.tries == 4 and "agent not running" in profile.error
    w["worker"].run_once(wait=True)
    assert profile_row(db, run).state == "error"


def test_old_captures_are_removed_after_7_days(client, db, lab_world):
    w = lab_world
    make_node(db)
    pack = make_lab(db)
    run = play_and_stop(client, db, w, pack)
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    path = profile_row(db, run).capture_path
    assert path and os.path.isfile(path)
    w["clock"].now = w["clock"].now + timedelta(days=8)
    assert w["worker"].profiles.prune_captures() == 1
    assert not os.path.exists(path) and profile_row(db, run).capture_path is None


# -- making the sensor VM ---------------------------------------------------------------


def test_the_sensor_is_made_from_its_template_with_one_card_per_bridge():
    pve = SensorPve(with_sensor=False)
    pve.vms[9003] = {"vmid": 9003, "name": "practice-sensor", "template": 1, "status": "stopped"}
    bridges = ["vmbr1001", "vmbr1002", "vmbr1003"]
    check = ensure_sensor(pve, node_hostname="opti1", pool="practice", bridges=bridges)
    assert check.state == "made"
    assert ("clone", 9003, SENSOR_VMID, "practice-sensor-live", False, "practice") in pve.calls
    assert pve.config[SENSOR_VMID]["net2"] == "virtio=02:44:57:53:03:EB,bridge=vmbr1003,firewall=0"
    assert pve.config[SENSOR_VMID]["onboot"] == 1
    assert pve.vms[SENSOR_VMID]["status"] == "running"
    # Next time it is just checked; stopped, it is started again.
    assert ensure_sensor(pve, node_hostname="opti1", pool="practice", bridges=bridges).state == "running"
    pve.vms[SENSOR_VMID]["status"] = "stopped"
    assert ensure_sensor(pve, node_hostname="opti1", pool="practice", bridges=bridges).state == "started"


def test_no_template_means_no_sensor_and_a_foreign_vm_is_left_alone():
    pve = SensorPve(with_sensor=False)
    assert ensure_sensor(pve, node_hostname="h", pool="practice", bridges=["vmbr1001"]).state == "no_template"
    pve.vms[SENSOR_VMID] = {"vmid": SENSOR_VMID, "name": "someones-vm", "template": 0, "status": "running"}
    assert ensure_sensor(pve, node_hostname="h", pool="practice", bridges=["vmbr1001"]).state == "taken"


def test_card_macs_match_dw_sensor():
    # dw-sensor turns 02:44:57:53:HH:LL back into lab<HHLL as a number>.
    assert sensor_mac(1003) == "02:44:57:53:03:EB" and int("03EB", 16) == 1003
    assert list(card_settings(["vmbr1001", "vmbr1020"])) == ["net0", "net1"]



def test_a_server_that_is_not_copying_says_so_instead_of_flagging(client, db, lab_world):
    """pve6, 2026-12-22: a sensor with no copier saw only broadcasts. The report must
    say the server was not copying, and must not call a right answer suspicious."""
    w = lab_world
    w["state"]["events"] = {}
    make_node(db)
    pack = make_lab(db)
    right = {"questions": {"q": {"correct": True, "tries": 1, "points": 5, "at": T0.isoformat()}}, "hints": {}}
    run = play_and_stop(client, db, w, pack, answers=right)
    for pve in w["pves"].values():
        pve.vms[SENSOR_VMID]["tags"] = "lab"
    w["clock"].now = w["clock"].now + timedelta(seconds=SETTLE_S + 1)
    w["worker"].run_once(wait=True)
    profile = profile_row(db, run)
    assert profile.state == "done"
    assert profile.descriptors["copied"] is False
    assert profile.contradiction is False
