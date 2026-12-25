"""Check permissions: what it says about a team's Proxmox server."""

import pytest

from app.services.lockdown.inspect import CannotSee, agent_on, cards_of, inspect_server

from .helpers import BR0, FakeServer, grant

TEAM = ["ana", "ben"]


def check(server, team=TEAM, own=()):
    return inspect_server(server, team_users=team, own_logins=own).report


def texts(report, level="fix"):
    return [f.text for f in report.findings if f.level == level]


def one(report, *words, level="fix"):
    found = [t for t in texts(report, level) if all(w in t for w in words)]
    assert len(found) == 1, texts(report, level)
    return found[0]


def test_a_locked_server_is_clean():
    report = check(FakeServer())
    assert texts(report) == [] and texts(report, "look") == [] and texts(report, "unknown") == []
    assert report.locked
    assert all(g["expected"] for g in report.grants)
    assert [g["kind"] for g in report.guests] == ["VM", "container"]
    assert report.guests[1]["cards"] == [{"card": "net0", "bridge": "vmbr1", "tag": 50}]


@pytest.mark.parametrize("missing", ["Sys.Audit", "VM.Audit", "Datastore.Audit", "Pool.Audit"])
def test_a_login_that_cannot_see_enough_gives_no_answer(missing):
    server = FakeServer()
    del server.login_privs[missing]
    with pytest.raises(CannotSee, match=missing):
        check(server)


def test_a_part_that_cannot_be_read_is_unknown_and_not_clean():
    server = FakeServer()
    server.broken = {"nodes/pve-a/network", "nodes/pve-a/qemu/101/config"}
    report = check(server)
    assert len(texts(report, "unknown")) == 2
    assert not report.locked


def test_accounts_that_do_not_belong():
    server = FakeServer()
    server.users["old@pve"] = {"enable": 1}
    server.users["gone@pve"] = {"enable": 0}
    server.users["expired@pve"] = {"enable": 1, "expire": 1000}
    server.users["ben@pve"] = {"enable": 1}
    server.users["ana@pve"]["enable"] = 0
    report = check(server, team=[*TEAM, "cat"])
    one(report, "old@pve", "not on this team")
    one(report, "ben@pve", "not in the group")
    one(report, "ana@pve", "turned off")
    one(report, "cat@pve", "no account")
    assert not any("gone@pve" in t or "expired@pve" in t for t in texts(report))


def test_a_server_without_a_team_should_have_no_student_logins():
    report = check(FakeServer(), team=None)
    assert len([t for t in texts(report) if "no team in ForgeRange" in t]) == 2


def test_extra_admins_and_tokens_are_for_a_person_to_judge():
    server = FakeServer()
    server.groups.append("admins")
    server.acl.append(grant("/", "group", "admins", "Administrator"))
    server.users["tech@pam"] = {"enable": 1, "groups": "admins", "tokens": [{"tokenid": "script"}]}
    report = check(server)
    assert texts(report) == []
    one(report, "tech@pam", "administrator", level="look")
    one(report, "tech@pam", "script", level="look")


def test_forgeranges_own_login_is_expected():
    server = FakeServer()
    server.users["forgerange@pve"] = {"enable": 1, "tokens": [{"tokenid": "lockdown"}]}
    server.acl.append(grant("/", "token", "forgerange@pve!lockdown", "Administrator"))
    assert check(server, own=["forgerange@pve!lockdown"]).locked


def test_students_as_administrators_are_caught():
    server = FakeServer()
    server.acl.append(grant("/", "group", "students", "Administrator"))
    report = check(server)
    one(report, "group students", "Administrator on /")
    assert not report.locked


def test_one_student_made_administrator_is_not_taken_for_staff():
    server = FakeServer()
    server.acl.append(grant("/", "user", "ana@pve", "Administrator"))
    server.reach["ana@pve"] = {BR0: {"SDN.Use": 1}}
    report = check(server)
    one(report, "ana@pve", "student account with full administrator")
    one(report, "ana@pve", "its own permission")
    one(report, "ana@pve", "management side")
    assert texts(report, "look") == []


def test_permissions_outside_the_group_and_missing_ones():
    server = FakeServer()
    server.acl.append(grant("/vms/101", "user", "ana@pve", "Administrator"))
    server.acl = [a for a in server.acl if a["path"] != "/storage/local"]
    report = check(server)
    one(report, "ana@pve", "/vms/101")
    one(report, "missing", "/storage/local")


def test_role_drift():
    server = FakeServer()
    server.roles["StudentVMAdmin"] |= {"Permissions.Modify"}
    del server.roles["StudentISOReader"]
    report = check(server)
    one(report, "StudentVMAdmin", "Permissions.Modify")
    one(report, "StudentISOReader", "missing")


def test_no_snapshots_is_right_during_an_event():
    server = FakeServer()
    server.roles["StudentVMAdmin"] -= {"VM.Snapshot"}
    report = check(server)
    assert report.locked
    one(report, "VM.Snapshot", "during an event", level="look")


def test_reaching_the_management_bridge_counts_inherited_rights():
    server = FakeServer()
    server.reach["ana@pve"] = {BR0: {"SDN.Use": 1}}
    report = check(server)
    assert "ben" not in one(report, "ana@pve", "vmbr0", "management")


def test_guests_on_the_wrong_network_or_outside_the_pool():
    server = FakeServer()
    server.guests[103] = ({"type": "qemu", "name": "kali"}, {"net0": "e1000=AA,bridge=vmbr0"})
    server.guests[900] = ({"type": "qemu", "name": "tpl", "template": 1}, {"net0": "virtio=AA,bridge=vmbr0"})
    report = check(server)
    one(report, "VM 103 (kali)", "vmbr0")
    one(report, "VM 103 (kali)", "pool")
    assert not any("900" in f.text for f in report.findings)


def test_guest_agent_is_asked_for_except_on_kali_boxes():
    server = FakeServer()
    server.guests[103] = ({"type": "qemu", "name": "web", "pool": "team"}, {"net0": "virtio=A,bridge=vmbr1,tag=50"})
    server.guests[104] = ({"type": "qemu", "name": "My-KALI-2", "pool": "team"}, {"net0": "virtio=B,bridge=vmbr1,tag=10"})
    report = check(server)
    one(report, "VM 103 (web)", "agent", level="look")
    assert not any("kali" in t.lower() and "agent" in t for t in texts(report))


def test_the_team_bridge():
    server = FakeServer()
    server.network[1] = {"iface": "vmbr1", "type": "bridge", "address": "10.9.0.2", "bridge_ports": ""}
    report = check(server)
    one(report, "vmbr1", "IP address")
    one(report, "vmbr1", "no network port")
    one(report, "vmbr1", "VLAN-aware")
    server.network.pop()
    one(check(server), "vmbr1", "missing")


def test_cluster_pool_and_storage():
    server = FakeServer()
    server.cluster.append({"type": "cluster", "name": "range"})
    server.pools, server.storage, server.content["vztmpl"] = [], ["local"], []
    report = check(server)
    one(report, "cluster")
    one(report, "pool team is missing")
    one(report, "no storage for students' disks", "rangedata")
    one(report, "container templates")


def test_reading_configs():
    assert cards_of({"net1": "name=eth1,bridge=vmbr1", "net0": "virtio=A,bridge=vmbr1,tag=100", "nets": "x"}) == [
        {"card": "net0", "bridge": "vmbr1", "tag": 100}, {"card": "net1", "bridge": "vmbr1", "tag": None}]
    assert agent_on({"agent": "1"}) and agent_on({"agent": "enabled=1,type=virtio"})
    assert not agent_on({}) and not agent_on({"agent": "enabled=0"})


def test_one_vlan_on_vmbr0_is_not_called_the_management_side():
    server = FakeServer()
    server.reach["ana@pve"] = {f"{BR0}/15": {"SDN.Use": 1}}
    server.guests[103] = ({"type": "qemu", "name": "kali", "pool": "team"},
                          {"net0": "virtio=A,bridge=vmbr0,tag=15", "agent": "1"})
    report = check(server)
    one(report, "a VLAN on vmbr0", "skips the team's firewall", "ana@pve")
    one(report, "VM 103", "vmbr0 (tag 15)")
    assert not any("management side" in t for t in texts(report))
