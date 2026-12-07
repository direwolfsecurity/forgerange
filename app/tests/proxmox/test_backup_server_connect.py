"""Connecting the Proxmox Backup Server with its root password typed once:
ForgeRange makes its own user and token there and keeps the secret."""

import pytest

from app.core.security import fernet_decrypt
from app.models.practice import PracticeBackupServer
from app.routes import practice_servers
from app.services.practice.server_setup import SetupError, connect_backup_server

from .test_practice_server_setup import PBS_FP, ROOT_PASSWORD, Reply, db  # noqa: F401  (db fixture)


class FakePbs:
    def __init__(self, stores=("labs",)):
        self.stores = list(stores)
        self.users = {"root@pam"}
        self.tokens: dict[str, str] = {}
        self.acl: set[tuple] = set()
        self.made = 0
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
        raise AssertionError(f"unexpected GET {path}")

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
        raise AssertionError(f"unexpected POST {path}")

    def put(self, path, data=None):
        self.calls.append(("PUT", path, data))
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
