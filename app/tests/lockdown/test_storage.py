# Big servers keep disks on rangedata, small ones on the installer's storage.

from app.services.lockdown.apply import make_plan, run_plan
from app.services.lockdown.inspect import Inspector

from .helpers import ChangingServer, FakeServer, grant
from .test_inspect import check, one, texts


def _small(server):
    server.storage = ["local", "local-lvm"]
    server.acl = [a for a in server.acl if a["path"] != "/storage/rangedata"]
    server.acl.append(grant("/storage/local-lvm", "group", "students", "StudentVMAdmin"))
    return server


def test_a_small_server_uses_the_installers_storage():
    server = _small(FakeServer())
    server.storage_info["local-lvm"] = {"content": "images,rootdir", "total": 400 * 10**9, "avail": 90 * 10**9}
    report = check(server)
    assert report.locked, texts(report)
    one(report, "local-lvm, 90 GB free of 400 GB", level="ok")
    assert not any("rangedata" in t for t in texts(report))


def test_rangedata_wins_when_a_server_has_both():
    server = FakeServer()
    server.storage.append("local-lvm")
    assert check(server).locked


def test_a_disabled_storage_does_not_count():
    server = _small(FakeServer())
    server.storage.append("rangedata")
    server.storage_info["rangedata"] = {"enabled": 0}
    assert check(server).locked


def test_storage_that_cannot_hold_containers_is_pointed_out():
    server = FakeServer()
    server.storage_info["rangedata"] = {"content": "images"}
    report = check(server)
    assert report.locked
    one(report, "rangedata", "container disks", level="look")


def test_lockdown_moves_the_right_from_rangedata_to_the_storage_that_exists():
    server = ChangingServer()
    server.storage = ["local", "local-lvm"]      # locked down before, with a right on a storage it lacks
    seen = Inspector(server, team_users=["ana", "ben"])
    seen.run()
    plan = make_plan(seen)
    assert not plan.by_hand
    changes = [s.text for s in plan.steps if "consoles" not in s.text]
    assert changes == ["Give the group students StudentVMAdmin on /storage/local-lvm",
                       "Take StudentVMAdmin on /storage/rangedata away from the group students"]
    assert run_plan(server, plan, "pve-a").failed == ""
    assert check(server).locked
