"""Team servers and the backup server: a section, a token and a nightly job each."""

import pytest

from app.core.security import fernet_encrypt
from app.models.admin_event import AdminEvent
from app.models.practice import PracticeBackupServer
from app.routes import practice_servers, team_proxmox
from app.services.lockdown import backups, setup, target
from app.services.lockdown.apply import make_plan, run_plan
from app.services.lockdown.backups import JOB, STORAGE, USER, TeamBackups, prepare_backup_server
from app.services.lockdown.inspect import inspect_server
from app.services.practice.server_setup import SetupError

from .helpers import ChangingServer
from .test_routes import ADDRESS, FP, PASSWORD, server, user  # noqa: F401 (fixtures)

TEAM = ["ana", "ben"]
PBS = "10.0.0.7"


class Pbs:
    """A pretend backup server with one datastore."""

    def __init__(self):
        self.sections, self.users, self.passwords = {""}, {"root@pam"}, {}
        self.tokens: dict[str, str] = {}
        self.acl: set[tuple] = set()
        self.prune: list[dict] = []
        self.store: dict = {"name": "store1"}
        self.groups: dict[str, list] = {}
        self.usage = {"store": "store1", "total": 8000, "used": 160, "avail": 7840, "estimated-full-date": 0}
        self.made = 0

    def get(self, path, **params):
        if path == "admin/datastore/store1/groups":
            return self.groups.get(params["ns"], [])
        return {"admin/datastore/store1/namespace": [{"ns": n} for n in self.sections],
                "access/users": [{"userid": u} for u in self.users],
                f"access/users/{USER}/token": [{"tokenid": t} for t in self.tokens],
                "config/prune": self.prune, "config/datastore/store1": self.store,
                "status/datastore-usage": [self.usage]}[path]

    def post(self, path, data=None):
        if path == "admin/datastore/store1/namespace":
            assert len(data["name"]) <= 32 and data.get("parent", "") in self.sections
            name = "/".join(p for p in (data.get("parent"), data["name"]) if p)
            assert name not in self.sections
            self.sections.add(name)
        elif path == "access/users":
            self.users.add(data["userid"])
            self.passwords[data["userid"]] = data["password"]
        elif path == "config/prune":
            self.prune.append(data)
        elif path.startswith(f"access/users/{USER}/token/"):
            token = f"{USER}!{path.split('/')[-1]}"
            assert token not in self.tokens and USER in self.users
            self.made += 1
            self.tokens[token] = f"team-secret-{self.made}"
            return {"tokenid": token, "value": self.tokens[token]}
        else:
            raise AssertionError(path)

    def put(self, path, data=None):
        if path == "access/acl":
            self.acl.add((data["path"], data["role"], data["auth-id"]))
        elif path == "access/password":
            self.passwords[data["userid"]] = data["password"]
        elif path == "config/datastore/store1":
            self.store.update(data)
        else:
            raise AssertionError(path)

    def delete(self, path, **params):
        del self.tokens[f"{USER}!{path.split('/')[-1]}"]


@pytest.fixture
def pbs():
    fake = Pbs()
    prepare_backup_server(fake, "store1", keep_login=False)
    return fake


def backups_of(pbs, name="pve-a", key="0a1b2c3d", server=PBS, fingerprint="AA:BB"):
    return TeamBackups(server=server, port=8007, datastore="store1", fingerprint=fingerprint, address="10.0.0.5",
                       name=name, key=key, open=lambda: pbs)


def see(server, target_backups, **more):
    return inspect_server(server, team_users=TEAM, backups=target_backups, **more)


def lock(server, target_backups):
    return run_plan(server, make_plan(see(server, target_backups)), "pve-a", target_backups)


# -- the backup server itself --


def test_preparing_the_backup_server_once_and_again():
    pbs = Pbs()
    password, _ = prepare_backup_server(pbs, "store1", keep_login=False)
    assert pbs.passwords[USER] == password and len(password) >= 32
    # This login reaches the teams' section only, never the practice templates.
    assert pbs.acl == {("/datastore/store1/teams", "DatastoreAdmin", USER)}
    assert pbs.prune[0]["ns"] == "teams" and pbs.store["gc-schedule"] == "daily"
    pbs.store["gc-schedule"] = "sat 18:15"
    assert prepare_backup_server(pbs, "store1", keep_login=True) == (None, [])
    assert pbs.store["gc-schedule"] == "sat 18:15" and len(pbs.prune) == 1
    # ForgeRange lost the password: a new one.
    again, _ = prepare_backup_server(pbs, "store1", keep_login=False)
    assert again != password and pbs.passwords[USER] == again


# -- a team's server --


def test_lockdown_connects_the_server_and_a_second_run_changes_nothing(pbs):
    server, mine = ChangingServer(), backups_of(pbs)
    result = lock(server, mine)
    assert result.failed == ""
    storage = server.stores[STORAGE]
    assert storage["namespace"] == "teams/pve-a-0a1b2c3d" and storage["username"] == f"{USER}!pve-a-0a1b2c3d"
    assert ("/datastore/store1/teams/pve-a-0a1b2c3d", "DatastoreBackup", storage["username"]) in pbs.acl
    assert [j["id"] for j in server.jobs] == [JOB] and server.jobs[0]["all"] == 1
    assert "team-secret" not in str(result)
    seen = see(server, mine)
    assert seen.report.locked and make_plan(seen).steps == []


class SlowRights(ChangingServer):
    """Its backup server doesn't know the new token's rights for the first few tries."""

    def __init__(self, refusals, message="create storage failed: range-backups: Cannot find datastore 'store1', "
                                         "check permissions and existence!"):
        super().__init__()
        self.refusals, self.message = refusals, message

    def post(self, path, data=None):
        if path == "storage" and self.refusals:
            self.refusals -= 1
            raise SetupError(f"Proxmox refused to change storage: HTTP 500 {self.message}")
        return super().post(path, data)


def test_lockdown_waits_until_the_backup_server_knows_the_new_token(pbs):
    server, mine, waits = SlowRights(3), backups_of(pbs), []
    mine.pause = waits.append
    assert lock(server, mine).failed == ""
    assert see(server, mine).report.locked
    # Longer than the 5 seconds the backup server remembers old rights for.
    assert len(waits) == 3 and (backups.RIGHTS_TRIES - 1) * backups.RIGHTS_WAIT_S > 5


@pytest.mark.parametrize("message, tries", [("Cannot find datastore 'store1'", backups.RIGHTS_TRIES),
                                            ("no route to host", 1)])
def test_a_backup_server_that_keeps_refusing_is_reported(pbs, message, tries):
    server, mine, waits = SlowRights(99, message), backups_of(pbs), []
    mine.pause = waits.append
    result = lock(server, mine)
    assert result.failed and message in str(result)
    assert 99 - server.refusals == tries and len(waits) == tries - 1


def test_each_server_can_only_use_its_own_section(pbs):
    lock(ChangingServer(), backups_of(pbs))
    lock(ChangingServer(), backups_of(pbs, name="pve-b", key="ffffffff"))
    tokens = {(path, who) for path, _, who in pbs.acl if "!" in who}
    assert tokens == {(f"/datastore/store1/teams/{s}", f"{USER}!{s}") for s in ("pve-a-0a1b2c3d", "pve-b-ffffffff")}


def test_a_rebuilt_and_renamed_server_gets_its_old_section_back(pbs):
    lock(ChangingServer(), backups_of(pbs))
    server = ChangingServer()
    lock(server, backups_of(pbs, name="team-6"))
    assert server.stores[STORAGE]["namespace"] == "teams/pve-a-0a1b2c3d"
    assert len(pbs.tokens) == 1 and pbs.made == 2


@pytest.mark.parametrize("change", [{"server": "10.0.0.8"}, {"fingerprint": "CC:DD"}])
def test_a_new_backup_server_is_connected_in_place_of_the_old(pbs, change):
    server = ChangingServer()
    lock(server, backups_of(pbs))
    new = Pbs()
    prepare_backup_server(new, "store1", keep_login=False)
    mine = backups_of(new, **change)
    assert lock(server, mine).failed == ""
    assert see(server, mine).report.locked and len(new.tokens) == 1 and len(server.jobs) == 1


def test_students_cant_see_the_backups_and_staff_can_restore(pbs):
    server = ChangingServer()
    server.realms["forgerange"] = {"type": "openid", **target.SELF_MADE_ACCOUNTS}
    lock(server, backups_of(pbs))
    rights = {(a["ugid"], a["roleid"]) for a in server.acl if a["path"] == f"/storage/{STORAGE}"}
    assert rights == {(target.STAFF_SIGNIN_GROUP, "PVEDatastoreUser")}


def test_without_a_backup_server_nothing_is_said_about_backups():
    seen = see(ChangingServer(), None)
    assert not [f for f in seen.report.findings if f.area == "backups"] and make_plan(seen).steps == []


def test_a_nightly_job_that_staff_changed_is_left_alone(pbs):
    server, mine = ChangingServer(), backups_of(pbs)
    lock(server, mine)
    server.jobs[0].update(enabled=0, schedule="12:00")
    seen = see(server, mine)
    assert make_plan(seen).steps == [] and [f.level for f in seen.report.findings if f.area == "backups"] == ["look"]


def test_when_the_backup_server_is_off_the_lockdown_is_still_done():
    def off():
        raise SetupError("Could not reach Proxmox: ConnectTimeout")
    mine = backups_of(None)
    mine.open = off
    server = ChangingServer()
    server.pools = ["team"]
    result = lock(server, mine)
    assert "range" in server.pools and result.failed.startswith("Connect this server to the backup server")
    assert "Could not log in to the backup server" in result.error


def test_a_refused_storage_never_shows_the_secret(pbs):
    server = ChangingServer()

    def refuse(path, data=None):
        raise SetupError(f"HTTP 400 {data}")
    server.post = refuse
    with pytest.raises(SetupError) as err:
        backups_of(pbs).connect(server)
    assert "team-secret" not in str(err.value) and "(secret)" in str(err.value)


# -- ForgeRange's own login --


def test_the_login_from_add_server_gets_the_right_to_take_snapshots():
    server = ChangingServer()
    server.roles[setup.ROLE] = set(setup.PRIVS) - {"VM.Snapshot"}
    seen = see(server, None)
    assert not seen.report.locked
    assert make_plan(seen, setting_up=True).steps == []       # "Add server" does it itself
    assert run_plan(server, make_plan(seen), "pve-a").failed == ""
    assert server.roles[setup.ROLE] == set(setup.PRIVS) and "VM.Snapshot" in setup.PRIVS
    assert see(server, None).report.locked


# -- the pages --


@pytest.fixture
def saved(db, pbs, monkeypatch):
    db.query(PracticeBackupServer).delete()
    row = PracticeBackupServer(server=PBS, port=8007, datastore="store1", username="forgerange@pbs!practice",
                               secret_encrypted=fernet_encrypt("s"), fingerprint=FP,
                               teams_username=USER, teams_secret_encrypted=fernet_encrypt("p"))
    db.add(row)
    db.flush()
    monkeypatch.setattr(team_proxmox, "teams_backup_api", lambda saved: pbs)
    monkeypatch.setattr(practice_servers, "saved_pbs_api", lambda saved: pbs)
    return row


def test_lock_down_from_the_page_then_the_usage(client, db, server, saved, pbs, monkeypatch):  # noqa: F811
    fake = ChangingServer(students=())
    monkeypatch.setattr(team_proxmox, "presented_fingerprint", lambda host: FP)
    monkeypatch.setattr(team_proxmox, "typed_api", lambda *a: fake)
    monkeypatch.setattr(team_proxmox, "typed_write_api", lambda *a: fake)
    login = {"username": "root@pam", "password": PASSWORD, "fingerprint": FP}
    base = f"/api/team-proxmox/servers/{server.id}"
    plan = client.post(f"{base}/check", json=login).json()["plan"]
    done = client.post(f"{base}/lock", json={**login, "plan": plan["key"]}).json()
    assert done["failed"] == "" and "team-secret" not in str(done)

    section = fake.stores[STORAGE]["namespace"]
    url = "/api/practice-servers/backup-server/usage"
    assert client.get(url).json()["sections"][0]["newest"] is None
    pbs.groups[section] = [{"last-backup": 100}, {"last-backup": 300}]
    out = client.get(url).json()
    assert (out["total"], out["used"], out["avail"]) == (8000, 160, 7840)
    assert out["sections"] == [{"section": section.split("/")[1], "server": server.name, "guests": 2, "newest": 300}]
    pbs.usage = {"store": "store1", "error": "disk gone"}
    assert client.get(url).status_code == 502


def test_a_server_locked_before_the_backup_server_was_ready_says_so(client, db, server, saved):  # noqa: F811
    def next_of():
        return next(r["next"] for r in client.get("/api/team-proxmox/servers").json()
                    if r["asset_id"] == str(server.id))
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    db.add(AdminEvent(kind="server.lockdown", server=server.name, ok=True, detail="", at=now - timedelta(hours=2)))
    db.flush()
    assert next_of() == "one_login"
    db.add(AdminEvent(kind=practice_servers.TEAMS_READY, server=PBS, ok=True, detail="", at=now - timedelta(hours=1)))
    db.flush()
    assert next_of() == "back_up"
    saved.teams_secret_encrypted = None
    db.flush()
    assert next_of() == "one_login"


def test_the_section_name_fits_the_backup_server(pbs):
    long = backups_of(pbs, name="The Very Long Name Of A Server!! 2027")
    lock(ChangingServer(), long)
    (made,) = [s for s in pbs.sections if s.startswith("teams/")]
    assert made == "teams/the-very-long-name-o-0a1b2c3d"
    assert backups.SECTION == "teams"
