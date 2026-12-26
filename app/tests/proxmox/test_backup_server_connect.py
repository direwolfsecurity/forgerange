"""Connecting the Proxmox Backup Server with its root password typed once:
ForgeRange makes its own user and token there and keeps the secret."""

import pytest

from app.core.security import fernet_decrypt
from app.models.practice import PracticeBackupServer
from app.routes import practice_servers
from app.services.practice.server_setup import NewDatastore, SetupError, connect_backup_server

from .test_practice_server_setup import PBS_FP, ROOT_PASSWORD, Reply, db  # noqa: F401  (db fixture)


class FakePbs:
    def __init__(self, stores=("labs",), disks=None):
        self.stores = list(stores)
        self.disks = disks if disks is not None else [
            {"name": "sda", "size": 512 * 1024 ** 3, "used": "partitions", "model": "System"},
            {"name": "sdb", "size": 1024 ** 4, "used": "unused", "model": "Big", "disk-type": "hdd"},
        ]
        self.tasks_waited: list[str] = []
        self.users = {"root@pam"}
        self.tokens: dict[str, str] = {}
        self.acl: set[tuple] = set()
        self.made = 0
        self.sections = [""]
        self.teams_refused = False
        self.calls: list[tuple] = []

    def get(self, path, **params):
        if path == "version":
            return {"version": "4.1.0"}
        if path == "admin/datastore":
            return [{"store": s} for s in self.stores]
        if path == "access/users":
            return [{"userid": u} for u in self.users]
        if path == "access/users/forgerange@pbs/token":
            return [{"tokenid": t} for t in self.tokens]
        if path == "access/acl":
            return [{"path": p, "roleid": r, "ugid": u} for p, r, u in self.acl]
        if path.endswith("/namespace"):
            return [{"ns": n} for n in self.sections]
        if path == "config/prune":
            return []
        if path.startswith("config/datastore/"):
            return {"gc-schedule": "daily"}
        if path == "nodes/localhost/disks/list":
            return [dict(d) for d in self.disks]
        raise AssertionError(f"unexpected GET {path}")

    def wait_task(self, node, upid, timeout_s):
        assert node == "localhost"
        self.tasks_waited.append(upid)

    def post(self, path, data=None):
        self.calls.append(("POST", path, data))
        if path == "access/users":
            self.users.add(data["userid"])
            return None
        if path == "access/users/forgerange@pbs/token/practice":
            assert "forgerange@pbs" in self.users
            self.made += 1
            value = f"pbs-secret-{self.made}"
            self.tokens["forgerange@pbs!practice"] = value
            return {"tokenid": "forgerange@pbs!practice", "value": value}
        if path.endswith("/namespace"):
            if self.teams_refused:
                raise SetupError("Proxmox refused to change it: HTTP 403")
            self.sections.append(data["name"])
            return None
        if path == "config/prune":
            return None
        if path == "config/datastore":
            self.stores.append(data["name"])
            return "UPID:localhost:create-datastore"
        if path == "nodes/localhost/disks/directory":
            assert data["filesystem"] == "ext4" and data["add-datastore"] == 1
            for d in self.disks:
                if d["name"] == data["disk"]:
                    d["used"] = "filesystem"
            self.stores.append(data["name"])
            return "UPID:localhost:dircreate"
        raise AssertionError(f"unexpected POST {path}")

    def put(self, path, data=None):
        self.calls.append(("PUT", path, data))
        if path == "access/password":
            return
        assert path == "access/acl"
        self.acl.add((data["path"], data["role"], data["auth-id"]))

    def delete(self, path, **params):
        self.calls.append(("DELETE", path, params))
        assert path == "access/users/forgerange@pbs/token/practice"
        del self.tokens["forgerange@pbs!practice"]


def test_a_fresh_backup_server_gets_a_user_a_token_and_rights():
    pbs = FakePbs()
    result = connect_backup_server(pbs, datastore=None, keep_token=False)
    assert result.datastore == "labs" and result.secret == "pbs-secret-1"
    assert pbs.users == {"root@pam", "forgerange@pbs"}
    for who in ("forgerange@pbs", "forgerange@pbs!practice"):
        for role in ("DatastoreBackup", "DatastoreReader"):
            assert ("/datastore/labs", role, who) in pbs.acl

    # Again, keeping the token: nothing new is made.
    calls = len(pbs.calls)
    again = connect_backup_server(pbs, datastore="labs", keep_token=True)
    assert again.secret is None and pbs.made == 1 and len(pbs.calls) == calls


def test_a_token_whose_secret_forgerange_lacks_is_replaced():
    pbs = FakePbs()
    pbs.users.add("forgerange@pbs")
    pbs.tokens["forgerange@pbs!practice"] = "lost"
    result = connect_backup_server(pbs, datastore=None, keep_token=False)
    assert result.secret == "pbs-secret-1"
    assert ("DELETE", "access/users/forgerange@pbs/token/practice", {}) in pbs.calls


@pytest.mark.parametrize("stores, asked, message", [
    ((), None, "no datastore yet"),
    (("a", "b"), None, "has 2 datastores: a, b"),
    (("a",), "zzz", "no datastore zzz"),
])
def test_datastore_problems(stores, asked, message):
    with pytest.raises(SetupError, match=message):
        connect_backup_server(FakePbs(stores), datastore=asked, keep_token=False)


@pytest.fixture
def pbs(monkeypatch):
    fake = FakePbs(stores=("labs", "other"))
    seen = {}

    def make(api_url, fingerprint, username, password):
        seen.update(api_url=api_url, fingerprint=fingerprint, username=username, password=password)
        return fake

    monkeypatch.setattr(practice_servers, "presented_fingerprint", lambda host, port: PBS_FP)
    monkeypatch.setattr(practice_servers, "make_pbs_api", make)
    return fake, seen


def test_connect_from_the_admin_page(client, db, pbs):
    fake, seen = pbs
    db.query(PracticeBackupServer).delete()
    body = {"ip": "10.10.35.7", "password": ROOT_PASSWORD, "fingerprint": PBS_FP}

    r = client.post("/api/practice-servers/backup-server/connect", json=body)
    assert r.status_code == 422 and "labs, other" in r.json()["detail"]

    r = client.post("/api/practice-servers/backup-server/connect", json=dict(body, datastore="labs"))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["configured"] and out["server"] == "10.10.35.7" and out["port"] == 8007
    assert out["datastore"] == "labs" and out["username"] == "forgerange@pbs!practice" and out["new_token"]
    assert ROOT_PASSWORD not in r.text and "pbs-secret" not in r.text
    assert seen == {"api_url": "https://10.10.35.7:8007/api2/json", "fingerprint": PBS_FP,
                    "username": "root@pam", "password": ROOT_PASSWORD}
    saved = db.query(PracticeBackupServer).one()
    assert fernet_decrypt(saved.secret_encrypted) == "pbs-secret-1" and saved.fingerprint == PBS_FP

    # Connect again: the token (and so every practice server's storage) is kept.
    r = client.post("/api/practice-servers/backup-server/connect", json=dict(body, datastore="labs"))
    assert r.json()["new_token"] is False and fake.made == 1
    assert fernet_decrypt(db.query(PracticeBackupServer).one().secret_encrypted) == "pbs-secret-1"


def test_connect_checks_the_certificate_before_the_password_goes(client, pbs):
    _, seen = pbs
    r = client.post("/api/practice-servers/backup-server/connect",
                    json={"ip": "10.10.35.7", "password": ROOT_PASSWORD, "fingerprint": ":".join(["CC"] * 32)})
    assert r.status_code == 409 and seen == {}


def test_pbs_login_uses_its_own_cookie(monkeypatch):
    import requests
    from app.services.practice.server_setup import PbsRootApi

    monkeypatch.setattr(requests.Session, "request",
                        lambda self, m, u, **k: Reply(200, {"ticket": "PBS:root@pam:T", "CSRFPreventionToken": "C"}))
    api = PbsRootApi("https://10.10.35.7:8007/api2/json", PBS_FP, "root@pam", ROOT_PASSWORD)
    assert api.session.cookies.get("PBSAuthCookie") == "PBS:root@pam:T"
    assert api.session.headers["CSRFPreventionToken"] == "C"


def test_a_datastore_is_made_in_a_folder():
    pbs = FakePbs(stores=())
    result = connect_backup_server(pbs, datastore=None, keep_token=False, create=NewDatastore())
    assert result.datastore == "forgerange"
    assert ("POST", "config/datastore", {"name": "forgerange", "path": "/mnt/datastore/forgerange",
                                         "comment": "ForgeRange practice lab templates"}) in pbs.calls
    assert pbs.tasks_waited == ["UPID:localhost:create-datastore"]
    assert "Datastore forgerange made on folder /mnt/datastore/forgerange" in result.lines
    assert ("/datastore/forgerange", "DatastoreBackup", "forgerange@pbs!practice") in pbs.acl


def test_a_datastore_is_made_on_an_empty_disk_only():
    pbs = FakePbs(stores=())
    with pytest.raises(SetupError, match="sda is not an empty disk"):
        connect_backup_server(pbs, datastore=None, keep_token=False,
                              create=NewDatastore(name="labs", kind="disk", disk="sda"))
    result = connect_backup_server(pbs, datastore=None, keep_token=False,
                                   create=NewDatastore(name="labs", kind="disk", disk="sdb"))
    assert result.datastore == "labs" and pbs.tasks_waited == ["UPID:localhost:dircreate"]


def test_an_existing_datastore_of_that_name_is_used_not_made_again():
    pbs = FakePbs(stores=("forgerange",))
    result = connect_backup_server(pbs, datastore=None, keep_token=False, create=NewDatastore())
    assert "already there" in result.lines[1] and not any(c[1] == "config/datastore" for c in pbs.calls)


@pytest.mark.parametrize("new, message", [
    (NewDatastore(name="bad name"), "may use letters"),
    (NewDatastore(path="/mnt/../etc"), "full path"),
    (NewDatastore(path="relative/dir"), "full path"),
])
def test_bad_datastore_requests_are_refused(new, message):
    with pytest.raises(SetupError, match=message):
        connect_backup_server(FakePbs(stores=()), datastore=None, keep_token=False, create=new)


def test_inspect_and_make_from_the_admin_page(client, db, pbs):
    fake, seen = pbs
    fake.stores = []
    db.query(PracticeBackupServer).delete()
    login = {"ip": "10.10.35.7", "password": ROOT_PASSWORD, "fingerprint": PBS_FP}

    looked = client.post("/api/practice-servers/backup-server/inspect", json=login)
    assert looked.status_code == 200, looked.text
    assert looked.json() == {"version": "4.1.0", "datastores": [],
                             "disks": [{"name": "sdb", "size": 1024 ** 4, "model": "Big", "type": "hdd"}]}
    assert fake.calls == []      # looking changes nothing

    r = client.post("/api/practice-servers/backup-server/connect",
                    json=dict(login, create={"name": "labs", "kind": "disk", "disk": "sdb"}))
    assert r.status_code == 200, r.text
    assert r.json()["datastore"] == "labs" and any("made on disk sdb" in line for line in r.json()["lines"])
    assert ROOT_PASSWORD not in r.text


def test_connecting_also_gets_it_ready_for_the_teams(client, db, pbs):
    fake, _ = pbs
    db.query(PracticeBackupServer).delete()
    body = {"ip": "10.10.35.7", "password": ROOT_PASSWORD, "fingerprint": PBS_FP, "datastore": "labs"}
    url = "/api/practice-servers/backup-server"

    fake.teams_refused = True
    out = client.post(f"{url}/connect", json=body).json()
    assert out["configured"] and out["teams_ready"] is False          # the practice templates still work
    assert any("Not ready for the teams' servers yet" in line for line in out["lines"])

    fake.teams_refused = False
    out = client.post(f"{url}/connect", json=body).json()
    saved = db.query(PracticeBackupServer).one()
    password = fernet_decrypt(saved.teams_secret_encrypted)
    assert out["teams_ready"] is True and saved.teams_username == "forgerange-teams@pbs"
    assert password not in str(out) and ("/datastore/labs/teams", "DatastoreAdmin", "forgerange-teams@pbs") in fake.acl

    # Again: the login is kept, so the team servers don't have to be done again.
    client.post(f"{url}/connect", json=body)
    db.expire_all()
    assert fernet_decrypt(db.query(PracticeBackupServer).one().teams_secret_encrypted) == password

    # Another server, typed by hand: the login was not for that one.
    out = client.put(url, json={"server": "10.10.35.9", "datastore": "labs", "username": "a@pbs!b",
                                "fingerprint": PBS_FP}).json()
    assert out["teams_ready"] is False


def test_the_saved_token_goes_in_the_header_proxmox_backup_server_reads():
    from app.services.practice.server_setup import PbsTokenApi
    api = PbsTokenApi("https://10.10.35.7:8007/api2/json", PBS_FP, "forgerange@pbs!practice", "s3")
    assert api.session.headers["Authorization"] == "PBSAPIToken=forgerange@pbs!practice:s3"
