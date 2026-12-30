"""Admin -> Proxmox: put the flag helper on a team's server."""

import json

import pytest

from app.models.admin_event import AdminEvent
from app.models.objective import FlagHelper
from app.routes import flag_helper
from app.services import flag_files
from app.services.infra.core_build import BuildError
from app.services.lockdown import setup

from .test_routes import PASSWORD, server, user  # noqa: F401 (fixtures)

BODY = {"password": PASSWORD, "ssh_fingerprint": "SHA256:x", "site": "https://range.example"}


class Shell:
    def __init__(self, fail="", says=b""):
        self.files, self.ran, self.fail, self.says, self.closed = {}, [], fail, says, False

    def put(self, data, path, mode=0o600):
        self.files[path] = (data, mode)

    def run(self, command, timeout=600):
        self.ran.append(command)
        return (1, self.says) if self.fail and self.fail in command else (0, b"")

    def close(self):
        self.closed = True


@pytest.fixture
def shell(monkeypatch, tmp_path):
    shell = Shell()
    monkeypatch.setattr(flag_helper, "make_shell", lambda *a: shell)
    monkeypatch.setattr(setup, "ROOT_CERTIFICATE", tmp_path / "none.crt")
    return shell


def put_on(client, server, **change):  # noqa: F811
    return client.post(f"/api/team-proxmox/servers/{server.id}/flag-helper", json={**BODY, **change})


def state(client, server):  # noqa: F811
    return next(r["flag_helper"] for r in client.get("/api/team-proxmox/servers").json()
                if r["asset_id"] == str(server.id))


def test_installs_it_tries_it_and_starts_it(client, db, server, shell):  # noqa: F811
    assert state(client, server) == "none"
    assert put_on(client, server).json() == {"installed": True, "error": ""}
    data, mode = shell.files[flag_files.CONFIG]
    config = json.loads(data)
    assert mode == 0o600 and config["url"] == BODY["site"]
    assert flag_files.helper_for(db, config["token"]).asset_id == server.id
    assert config["token"] not in db.get(FlagHelper, server.id).token_hash
    assert "--once" in shell.ran[1] and "restart dw-flag-helper" in shell.ran[2] and shell.closed
    assert state(client, server) == "silent"            # until its first call
    call = client.post("/api/flag-helper/work", json={"version": flag_files.HELPER_VERSION, "guests": []},
                       headers={"Authorization": "Bearer " + config["token"]})
    assert call.json() == {"wait": flag_files.WAIT_S, "flags": []}
    assert state(client, server) == "ok"


def test_the_version_here_is_the_programs_own():
    assert f"\nVERSION = {flag_files.HELPER_VERSION}\n" in (flag_files.FILES / "dw-flag-helper").read_text()


def test_makes_the_server_trust_the_range_first(client, server, shell, monkeypatch, tmp_path):  # noqa: F811
    root = tmp_path / "root.crt"
    root.write_text("cert")
    monkeypatch.setattr(setup, "ROOT_CERTIFICATE", root)
    assert put_on(client, server).json()["installed"]
    assert shell.files[setup.CERTIFICATE_ON_SERVER][0] == b"cert"


def test_says_why_when_the_try_fails_and_never_starts_it(client, db, server, shell):  # noqa: F811
    shell.fail, shell.says = "--once", b"certificate verify failed"
    assert put_on(client, server).json() == {"installed": False, "error": "certificate verify failed"}
    assert not any("systemctl" in c for c in shell.ran)
    row = db.query(AdminEvent).filter(AdminEvent.kind == "server.flag_helper", AdminEvent.server == server.name).one()
    assert row.ok is False and PASSWORD not in row.detail


def test_needs_https_and_a_login_that_works(client, server, shell, monkeypatch):  # noqa: F811
    assert put_on(client, server, site="http://range.example").status_code == 422
    assert shell.ran == []

    def refuse(*a):
        raise BuildError("The host did not take that password.")
    monkeypatch.setattr(flag_helper, "make_shell", refuse)
    assert put_on(client, server).status_code == 422
