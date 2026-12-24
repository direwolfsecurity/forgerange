"""Lock down: which changes it plans, in what order, and what it never does."""

import re

from app.services.lockdown import target
from app.services.lockdown.apply import make_password, make_plan, may_run, run_plan
from app.services.lockdown.inspect import inspect_server

from .helpers import ChangingServer, grant, untouched_server

TEAM = ["ana", "ben"]


def plan_for(server, team=TEAM, own=()):
    return make_plan(inspect_server(server, team_users=team, own_logins=own))


def lock(server, team=TEAM):
    plan = plan_for(server, team)
    return run_plan(server, plan, "pve-a")


def test_a_locked_server_needs_no_changes():
    plan = plan_for(ChangingServer())
    assert plan.steps == [] and plan.by_hand == [] and plan.blocked == ""


def test_an_open_server_ends_up_locked_and_a_second_run_changes_nothing():
    server = untouched_server()
    result = lock(server)
    assert result.failed == "" and result.not_run == []
    seen = inspect_server(server, team_users=TEAM)
    left = [f for f in seen.report.findings if f.level in ("fix", "unknown")]
    assert [f.text for f in left] == ["VM 103 (kali-2) is connected to vmbr0 (tag 15), not vmbr1. "
                                      "It stays connected until someone changes it."]
    assert make_plan(seen).steps == []


def test_old_accounts_are_turned_off_and_staff_are_left_alone():
    server = untouched_server()
    lock(server)
    assert {u: a["enable"] for u, a in server.users.items()} == {
        "root@pam": 1, "teacher@pam": 1, "instructor@pve": 1, "ana@pve": 1, "ben@pve": 1, "old1@pve": 0, "old2@pve": 0}
    assert not [c for c in server.changes if re.search(r"root@pam|teacher@pam", str(c))]
    assert ("/", "teacher@pam") in {(a["path"], a["ugid"]) for a in server.acl}


def test_guests_are_only_put_in_the_pool():
    server = untouched_server()
    lock(server)
    assert {g["pool"] for g, _ in server.guests.values()} == {target.POOL}
    assert not [path for _, path, _ in server.changes if "/qemu" in path or "/lxc" in path or "/network" in path]


def test_only_open_consoles_of_students_are_closed():
    server = untouched_server()
    lock(server)
    assert [c["type"] for c in server.consoles] == ["qmclone", "vncproxy"]     # a running task, and root's console


def test_rights_are_given_before_any_are_taken_away():
    server = untouched_server()
    lock(server)
    acl = [bool(data.get("delete")) for _, path, data in server.changes if path == "access/acl"]
    assert acl == sorted(acl) and any(acl)


def test_it_stops_at_the_first_failure_and_can_be_run_again():
    server = untouched_server()
    server.fail_on = "pools"
    result = lock(server)
    assert result.failed == "Make the pool team" and "500" in result.error and result.not_run
    assert result.passwords == [] and "ana@pve" not in server.users
    server.fail_on = ""
    assert lock(server).failed == ""


def test_a_failed_new_account_still_shows_its_password_as_unsure():
    server = untouched_server()
    server.fail_on = "access/users"
    result = lock(server)
    assert [(p["account"], p["sure"]) for p in result.passwords] == [("instructor@pve", False)]


def test_a_student_with_own_or_other_group_rights_loses_them():
    server = ChangingServer()
    server.groups.append("bosses")
    server.users["ana@pve"]["groups"] = "bosses,students"
    server.acl += [grant("/", "group", "bosses", "Administrator"), grant("/", "user", "ben@pve", "Administrator")]
    assert lock(server).failed == ""
    assert server.users["ana@pve"]["groups"] == "students"
    assert "ben@pve" not in {a["ugid"] for a in server.acl}
    assert not any(a["admin"] for a in inspect_server(server, team_users=TEAM).report.accounts if a["kind"] == "team")


def test_a_server_without_a_team_turns_every_student_off():
    server = ChangingServer()
    lock(server, team=None)
    assert [u for u, a in server.users.items() if a["enable"]] == ["root@pam", "instructor@pve"]


def test_snapshots_taken_away_for_an_event_are_not_given_back():
    server = ChangingServer()
    server.roles[target.VM_ROLE] -= target.EVENT_REMOVES
    assert plan_for(server).steps == []
    server.roles[target.VM_ROLE].add("VM.Allocate.Extra")
    lock(server)
    assert server.roles[target.VM_ROLE] == target.ROLES[target.VM_ROLE] - target.EVENT_REMOVES


def test_players_proxmox_cannot_name_or_that_are_staff_are_left_to_a_person():
    plan = plan_for(ChangingServer(), team=[*TEAM, "a,b", "instructor", "root@pam!x"])
    assert plan.steps == [] and len(plan.by_hand) == 3
    assert any("instructor@pve" in t and "Rename" in t for t in plan.by_hand)


def test_blocked_on_a_cluster_or_when_something_could_not_be_read():
    server = untouched_server()
    server.cluster.append({"type": "cluster", "name": "old"})
    assert "cluster" in plan_for(server).blocked
    server = untouched_server()
    server.broken.add("pools")
    plan = plan_for(server)
    assert "could not be read" in plan.blocked and plan.steps == []


def test_the_key_changes_with_the_plan():
    server = untouched_server()
    first = plan_for(server).key
    assert plan_for(server).key == first
    server.guests[104] = ({"type": "qemu", "name": "late"}, {})
    assert plan_for(server).key != first


def test_who_may_run_it():
    seen = inspect_server(untouched_server(), team_users=TEAM, own_logins=["forgerange@pve!t"])
    assert may_run(seen, "root@pam") and may_run(seen, "teacher@pam")
    assert not may_run(seen, "old1@pve") and not may_run(seen, "nobody@pve")


def test_passwords_are_long_enough_and_easy_to_read():
    word = make_password()
    assert re.fullmatch(r"(\w{4}-){2}\w{4}", word) and not set(word) & set("0O1lI")
    assert make_password() != word
