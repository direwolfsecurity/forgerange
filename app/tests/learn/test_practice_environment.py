"""The environment half of a Practice level: what a lab may ask for, what each
level gets, how it is built inside the target, and what a student may see.
Design: docs/design/practice_environment.md. The real network check is
scripts/practice_environment_e2e.py."""

import copy
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.models.enums import RoleType
from app.models.learn import ContentPack
from app.models.practice import LearningStatement, PracticeRun
from app.services.learn.packs import _refs
from app.services.practice.environment import (
    MOVED_PORTS, NEIGHBOR_HOSTS, describe_level, describe_run, resolve,
)
from app.services.practice.lab import answer_hash, check_lab, render_for_player
from app.services.practice.scoring import is_right
from app.services.practice.solve_profile import summarize
from runtime import practice_environment
from runtime.practice_builder import LabBuild, PracticeBuilder

from .helpers import make_user
from .test_practice_labs import lab_doc
from .test_practice_runs import FakePve, db, make_node, play, world  # noqa: F401  (fixtures)
from .test_practice_scoring import say

LAB = {"machine": "target", "port": 22, "neighbors": ["web", "mail", "printer"]}


def env_doc(**environment):
    doc = lab_doc()
    doc["environment"] = {**LAB, **environment}
    doc["tasks"][0]["questions"][0] = {"id": "port", "ask": "Which port is open?", "fact": "port", "points": 10}
    return doc


def make_env_lab(db):  # noqa: F811
    settings, tasks, errors = check_lab(env_doc(), "find-the-service", _refs)
    assert errors == []
    pack = ContentPack(pack_key="find-the-service", type="lab", title="Find the service", version="1.1.0",
                       level="intro", minutes=30, items=tasks, settings=settings, item_count=len(tasks), source="upload")
    db.add(pack)
    db.flush()
    return pack


# -- lab.json ---------------------------------------------------------------------


def test_a_good_environment_is_kept():
    settings, _, errors = check_lab(env_doc(), "x", _refs)
    assert errors == [] and settings["environment"] == LAB


def test_a_lab_without_one_stays_instructions_only():
    settings, tasks, errors = check_lab(lab_doc(), "x", _refs)
    assert errors == [] and "environment" not in settings
    assert resolve(settings.get("environment"), 5) is None
    # Nothing is hidden: the student is only given less text.
    assert [m["ip"] for m in render_for_player(settings, tasks, 5)["machines"]] == ["10.13.13.10", "10.13.13.50"]


@pytest.mark.parametrize("change, message", [
    (lambda d: d["environment"].update(machine="kali"), "machine must be one of the targets"),
    (lambda d: d["environment"].update(port=0), "normal TCP port"),
    (lambda d: d["environment"].update(port=True), "normal TCP port"),
    (lambda d: d["environment"].update(port="port"), "not a fact from a run-facts step"),
    (lambda d: d["environment"].update(neighbors=["web"] * 4), "up to 3"),
    (lambda d: d["environment"].update(neighbors=["ssh"]), "up to 3"),
    (lambda d: d["environment"].update(neighbors=[{}]), "up to 3"),
    (lambda d: d["environment"].update(level=5), "unknown fields"),
    (lambda d: d.update(environment=["target"]), "must be an object"),
    (lambda d: d.update(objective="Find the service on {target_ip}."), "shows the target's address"),
    (lambda d: d["tasks"][0]["questions"][0].update(ask="Which port on {target_ip}?"), "shows the target's address"),
    (lambda d: d["setup"].append({"machine": "target", "do": "run-facts", "command": "/x", "facts": ["port"]}),
     "already makes the fact port"),
])
def test_bad_environments_are_refused(change, message):
    doc = copy.deepcopy(env_doc())
    change(doc)
    _, _, errors = check_lab(doc, "x", _refs)
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("answer", [{"answers": ["22/tcp"]}, {"answer_sha256": [answer_hash("22")]}])
def test_the_normal_port_cannot_be_a_fixed_answer(answer):
    doc = env_doc()
    question = doc["tasks"][0]["questions"][0]
    del question["fact"]
    question.update(answer)
    _, _, errors = check_lab(doc, "x", _refs)
    assert any('Use "fact": "port" instead' in e for e in errors), errors


# -- what each level gets ----------------------------------------------------------


def test_each_level_adds_to_the_one_below():
    novice, competent, expert = (resolve(LAB, n) for n in (1, 3, 5))
    assert (novice["moved_port"], novice["firewall"], novice["neighbors"]) == (None, False, [])
    assert competent["moved_port"] in MOVED_PORTS and not competent["firewall"] and competent["neighbors"] == []
    assert expert["moved_port"] in MOVED_PORTS and expert["firewall"]
    assert [n["kind"] for n in expert["neighbors"]] == ["web", "mail", "printer"]
    for _ in range(50):
        ips = [n["ip"] for n in resolve(LAB, 5)["neighbors"]]
        assert len(set(ips)) == 3 and not {"10.13.13.10", "10.13.13.50", "10.13.13.54"} & set(ips)
    assert not set(NEIGHBOR_HOSTS) & {10, *range(50, 55)}


def test_the_moved_port_is_never_the_normal_one():
    assert all(resolve({**LAB, "port": 8022}, 3)["moved_port"] != 8022 for _ in range(300))


def test_the_words():
    assert describe_level(LAB, 1) == "" and describe_level(None, 5) == ""
    assert "normal port" in describe_level(LAB, 3) and "firewall" not in describe_level(LAB, 3)
    assert "3 other machines" in describe_level(LAB, 5)
    assert "other machine" not in describe_level({**LAB, "neighbors": []}, 5)
    plan = {"environment": {**resolve(LAB, 5), "moved_port": 8022}}
    assert describe_run(plan) == "Moved port, firewall, 3 other machines"
    assert describe_run(plan, for_teacher=True) == "Moved to port 8022, firewall, 3 other machines"
    assert describe_run({"environment": resolve(LAB, 1)}) == "Normal port"
    # Runs from before environments, whatever their level.
    assert describe_run({"machines": []}) == describe_run(None) == "Instructions only"


# -- building it --------------------------------------------------------------------


def build(level, *, setup=(), environment=LAB, facts_out=""):
    pve = FakePve()
    machines = [{"id": "kali", "role": "attacker", "template": "practice-kali"},
                {"id": "target", "role": "target", "template": "practice-target"}]
    plan = resolve(environment, level)
    if facts_out:
        real = pve.guest_exec

        def guest_exec(vmid, command, *, node_hostname=None):
            pid = real(vmid, command, node_hostname=node_hostname)
            if command[-1] == "/opt/pick":
                pve._exec[pid]["out-data"] = facts_out
            return pid

        pve.guest_exec = guest_exec
    builder = PracticeBuilder(pve, node_hostname="n")
    builder.build(LabBuild(bridge="vmbr1001", pool="practice", machines=machines, setup=list(setup), environment=plan))
    return pve, builder, plan


def test_novice_changes_nothing_and_does_not_wait_for_the_target():
    pve, builder, _ = build(1)
    assert pve.scripts == [] and pve.files == {} and builder.facts == {"port": "22"}


def test_competent_moves_the_port_inside_the_target():
    pve, builder, plan = build(3)
    port = plan["moved_port"]
    assert builder.facts == {"port": str(port)}
    assert list(pve.files) == [(110011, practice_environment.RULES_FILE)]
    rules = pve.files[(110011, practice_environment.RULES_FILE)]
    assert f"tcp dport {port} redirect to :22" in rules and "tcp dport 22 reject with tcp reset" in rules
    assert "        drop\n" not in rules
    scripts = [s for vmid, s in pve.scripts if vmid == 110011]
    assert len(scripts) == len(pve.scripts)                       # Kali is never touched
    waited, loaded = (next(i for i, s in enumerate(scripts) if text in s) for text in ("sport = :22", "nft -c -f"))
    assert waited < loaded


def test_expert_adds_the_firewall_and_the_other_machines():
    pve, _, plan = build(5)
    rules = pve.files[(110011, practice_environment.RULES_FILE)]
    assert "        drop\n" in rules and "icmp" in rules and "reject" not in rules
    made = [s for _, s in pve.scripts if "ip netns add" in s]
    assert len(made) == 3 and len([c for c in pve.calls if c[0] == "clone"]) == 2   # no extra VMs
    for script, neighbor in zip(made, plan["neighbors"]):
        assert f"addr add {neighbor['ip']}/24" in script and f"neighbor.py {neighbor['kind']}" in script
        assert "address bc:24:11:" in script


def test_a_service_picked_at_start_is_moved_too():
    step = {"machine": "target", "do": "run-facts", "command": "/opt/pick", "facts": ["service", "port"]}
    environment = {"machine": "target", "port": "port", "neighbors": []}
    pve, builder, plan = build(3, setup=[step], environment=environment, facts_out="service=telnet\nport=23\n")
    assert builder.facts == {"service": "telnet", "port": str(plan["moved_port"])}
    assert "redirect to :23" in pve.files[(110011, practice_environment.RULES_FILE)]
    _, builder, _ = build(1, setup=[step], environment=environment, facts_out="service=telnet\nport=23\n")
    assert builder.facts == {"service": "telnet", "port": "23"}


def test_a_bad_port_fact_stops_the_lab():
    step = {"machine": "target", "do": "run-facts", "command": "/opt/pick", "facts": ["port"]}
    with pytest.raises(practice_environment.EnvironmentFailed, match="not a port number"):
        build(3, setup=[step], environment={"machine": "target", "port": "port"}, facts_out="port=none\n")


def test_the_neighbor_program_is_valid_python():
    compile(practice_environment.NEIGHBOR_SCRIPT, "neighbor.py", "exec")


# -- a student's run -----------------------------------------------------------------


def test_levels_2_and_4_can_no_longer_be_started(client, db, world):  # noqa: F811
    make_node(db)
    pack = make_env_lab(db)
    for level in (2, 4):
        r = play(client, pack, level=level)
        assert r.status_code == 422 and "Novice, Competent, Expert" in r.json()["detail"]


def test_an_old_run_keeps_its_level_and_says_instructions_only(client, db, world):  # noqa: F811
    from datetime import datetime, timezone
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    pack = make_env_lab(db)
    db.add(PracticeRun(user_id=world["student"].id, content_pack_id=pack.id, pack_key=pack.pack_key,
                       pack_version="1.0.0", title=pack.title, level=4, state="stopped", score=10,
                       plan={"machines": pack.settings["machines"], "tasks": pack.items}, ready_at=now, stopped_at=now))
    db.flush()
    [run] = client.get(f"/api/practice/labs/{pack.id}/my-runs").json()
    assert (run["level"], run["level_name"], run["environment"]) == (4, "Proficient", "Instructions only")
    assert run["machines"][1]["ip"] == "10.13.13.50"


def test_an_expert_run_from_play_to_answer(client, db, world, auth_as):  # noqa: F811
    make_node(db)
    pack = make_env_lab(db)
    lab = client.get(f"/api/practice/labs/{pack.id}", params={"level": 5}).json()
    assert [m["ip"] for m in lab["lab_machines"]] == ["10.13.13.10", None]
    assert [bool(level["environment"]) for level in lab["levels"]] == [False, True, True]

    run_id = play(client, pack, level=5).json()["id"]
    world["worker"].run_once(wait=True)
    stored = db.get(PracticeRun, UUID(run_id))
    assert stored.state == "running", stored.error
    port = str(stored.plan["environment"]["moved_port"])
    assert stored.facts == {"port": port}

    # The student is told what they are up against, but not the port, the target or the other machines.
    view = client.get(f"/api/practice/runs/{run_id}").json()
    assert view["environment"] == "Moved port, firewall, 3 other machines"
    assert view["machines"] == [{"id": "kali", "role": "attacker", "ip": "10.13.13.10"},
                                {"id": "target", "role": "target", "ip": None}]
    for secret in ("10.13.13.50", port, *(n["ip"] for n in stored.plan["environment"]["neighbors"])):
        assert f"'{secret}'" not in str(view) and secret not in str(view["machines"])

    assert not say(client, run_id, "port", "22").json()["correct"]
    assert say(client, run_id, "port", f"{port}/tcp").json()["correct"]
    launched = db.query(LearningStatement).filter(LearningStatement.practice_run_id == stored.id,
                                                  LearningStatement.verb.like("%launched")).one()
    assert launched.context["environment"] == {"moved_port": True, "firewall": True, "neighbors": 3}

    # The teacher sees the port.
    auth_as(make_user(db, RoleType.super_admin))
    row = next(r for r in client.get("/api/operations/running").json()["labs"] if r["id"] == run_id)
    assert row["environment"] == f"Moved to port {port}, firewall, 3 other machines"


def test_a_port_fact_may_be_typed_like_nmap_prints_it():
    run = SimpleNamespace(flags={}, facts={"port": "8022", "service": "ssh"})
    assert is_right(run, {"fact": "port"}, "8022/TCP ") and not is_right(run, {"fact": "port"}, "8022/udp")
    assert not is_right(run, {"fact": "service"}, "ssh/tcp")


# -- the sensor ----------------------------------------------------------------------


def flow(src, dst, port):
    return {"t": "flow", "start": 10.0, "end": 11.0, "src": src, "sport": 40000, "dst": dst, "dport": port,
            "proto": "TCP", "pkts_out": 3, "pkts_back": 2, "bytes_out": 100, "bytes_back": 50}


def test_neighbor_traffic_counts_but_does_not_explain_an_answer():
    kali, target, web, mail = "10.13.13.10", "10.13.13.50", "10.13.13.77", "10.13.13.99"
    right = {"questions": {"q": {"correct": True, "tries": 1, "at": "2026-12-24T00:00:00+00:00"}}}
    base = dict(attackers=[kali], targets=[target], neighbors=[web, mail], window_start=0, window_end=60, answers=right)
    only_neighbor = summarize([flow(kali, web, 80)], **base)
    d = only_neighbor["descriptors"]
    assert (d["flow_count"], d["neighbors"], d["neighbors_touched"], d["bytes_on_wire"]) == (1, 2, 1, 150)
    assert only_neighbor["contradiction"] is True
    assert summarize([flow(kali, web, 80), flow(kali, target, 8022)], **base)["contradiction"] is False
