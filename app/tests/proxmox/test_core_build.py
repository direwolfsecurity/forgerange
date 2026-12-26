# "Build the grey core": build-core.sh run on a Proxmox host over SSH, with a
# stand-in for the host (no SSH, no Proxmox).

import pytest

from app.models.enums import RoleType
from app.routes import core_build as route
from app.services.infra import core_build as cb
from app.services.infra.core_build import BuildError, BuildOptions, CoreBuild, Progress

from .helpers import make_user

FP = "SHA256:abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"

BUILD_LOG = (
    "@@step preflight\n"
    "\x1b[1m== Preflight\x1b[0m\n"
    "   ok    bridge vmbr1\n"
    "@@step create\n"
    "== Create the containers\n"
    "@@step check\n"
    "   ok    root-a\n"
    "@@done checks=0\n"
    "@@exit 0\n"
)


DRIVES = (
    "\n\x1b[1m== The drives of this server\x1b[0m\n"
    "@@disk /dev/sda|1000204886016|used|GTA060|Hitachi HUA721|this server is using it (mounted)\n"
    "@@disk /dev/sdb|4000787030016|old|22C0A1|TOSHIBA MG08|not empty: ddf_raid_member\n"
    "@@disk nonsense\n"
    "@@data-storage rangedata no\n"
)


class FakeHost:
    """A Proxmox host: answers the commands CoreBuild sends, keeps the files it is given."""

    def __init__(self, log_after_start=BUILD_LOG, running=False, is_proxmox=True, gateway_rc=0, existing_log=None):
        self.commands: list[str] = []
        self.files: dict[str, tuple[bytes, int]] = {}
        self.log = existing_log.encode() if existing_log is not None else None
        self.log_after_start = log_after_start
        self.running = running
        self.is_proxmox = is_proxmox
        self.gateway_rc = gateway_rc
        self.closed = False

    def run(self, command, timeout=600):
        self.commands.append(command)
        if command.startswith("command -v pct"):
            return (0 if self.is_proxmox else 1), b""
        if command.startswith("systemctl is-active"):
            return (0 if self.running else 3), b""
        if "--disks" in command:
            return 0, DRIVES.encode()
        if command.startswith("test -f"):
            return (0 if self.log is not None else 1), b""
        if "standalone-gateway.sh" in command:
            return self.gateway_rc, b"== Standalone gateway\n   ok    wrote it\n"
        if command.startswith(": >"):
            self.log = b""
            return 0, b""
        if command.startswith("systemd-run"):
            self.log = (self.log or b"") + self.log_after_start.encode()
            return 0, b""
        if command.startswith("tail -c +"):
            start = int(command.split("+", 1)[1].split()[0]) - 1
            return 0, (self.log or b"")[start:start + cb.READ_CHUNK]
        return 0, b""

    def put(self, data, path, mode=0o600):
        self.files[path] = (data, mode)

    def close(self):
        self.closed = True


def build(host, **opts):
    progress = Progress()
    CoreBuild(host, BuildOptions(**opts), progress, bundle=lambda: b"tarball", sleep=lambda s: None).run()
    return progress


def test_the_command_line_quotes_and_never_holds_the_password():
    opts = BuildOptions(go=True, storage="local-lvm", skip=["mirror", "syslog"], container_password="s3cret")
    line = cb.start_command(opts)
    assert line.startswith("systemd-run --unit=direwolf-core-build --collect")
    assert "--unattended --go --storage local-lvm --skip mirror,syslog" in line
    assert "s3cret" not in line
    assert f"CORE_ROOT_PASSWORD_FILE={cb.PASSWORD_PATH}" in line
    assert "echo \"@@exit $?\"" in line
    assert "CORE_ROOT_PASSWORD_FILE" not in cb.start_command(BuildOptions(go=False, container_password="x"))


def test_markers_follow_the_steps():
    p = Progress()
    for line in ["@@step preflight", "@@step create", "@@done checks=2", "@@exit 0"]:
        assert cb.read_marker(line, p)
    assert not cb.read_marker("== Preflight", p)
    assert p.steps_done == ["preflight", "create"] and p.step is None
    assert p.checks_failed == 2 and p.exit_code == 0
    t = Progress()
    cb.read_marker("@@done test", t)
    assert t.test_mode


def test_a_whole_build_sends_the_repo_starts_the_unit_and_reads_the_log():
    host = FakeHost()
    p = build(host, go=True, container_password="s3cret")
    assert host.files[cb.BUNDLE_PATH] == (b"tarball", 0o600)
    assert host.files[cb.PASSWORD_PATH] == (b"s3cret\n", 0o600)
    started = [c for c in host.commands if c.startswith("systemd-run")]
    assert len(started) == 1 and "--go" in started[0]
    assert any("tar -xzf" in c and "--strip-components=1" in c for c in host.commands)
    assert p.exit_code == 0 and p.checks_failed == 0
    assert p.steps_done == ["preflight", "create", "check"]
    assert "== Preflight" in p.lines                      # colours taken out
    assert not any(line.startswith("@@") for line in p.lines)
    assert not any("s3cret" in c for c in host.commands)


def test_test_mode_sends_no_password_file():
    host = FakeHost(log_after_start="@@step preflight\n@@done test\n@@exit 0\n")
    p = build(host, go=False, container_password="s3cret")
    assert cb.PASSWORD_PATH not in host.files
    assert p.test_mode


def test_the_standalone_gateway_runs_first_and_its_failure_stops_the_build():
    host = FakeHost()
    build(host, go=True, standalone=True)
    gateway = next(i for i, c in enumerate(host.commands) if "standalone-gateway.sh" in c)
    start = next(i for i, c in enumerate(host.commands) if c.startswith("systemd-run"))
    assert gateway < start and "--go" in host.commands[gateway]

    failing = FakeHost(gateway_rc=1)
    with pytest.raises(BuildError, match="standalone-gateway.sh stopped"):
        build(failing, go=True, standalone=True)
    assert not any(c.startswith("systemd-run") for c in failing.commands)


def test_refuses_a_host_that_is_not_proxmox_or_is_already_building():
    with pytest.raises(BuildError, match="Proxmox host"):
        build(FakeHost(is_proxmox=False))
    busy = FakeHost(running=True)
    with pytest.raises(BuildError, match="already running"):
        build(busy, go=True)
    assert cb.BUNDLE_PATH not in busy.files


def test_refuses_boxes_that_cannot_be_left_out_and_odd_storage():
    with pytest.raises(BuildError, match="can't be left out"):
        build(FakeHost(), skip=["resolver"])
    with pytest.raises(BuildError, match="storage"):
        build(FakeHost(), storage="local lvm; rm")


def test_follow_reads_a_build_that_was_started_before():
    host = FakeHost(existing_log=BUILD_LOG, running=False)
    p = build(host, follow_only=True)
    assert p.exit_code == 0
    assert not any(c.startswith("systemd-run") for c in host.commands)
    assert cb.BUNDLE_PATH not in host.files
    with pytest.raises(BuildError, match="build log"):
        build(FakeHost(), follow_only=True)


def test_a_build_that_dies_without_finishing_is_reported():
    host = FakeHost(log_after_start="@@step preflight\n== Preflight\n")
    host.running = False
    with pytest.raises(BuildError, match="stopped on the host without finishing"):
        build(host, go=True)


def test_a_failed_build_core_keeps_its_exit_code():
    host = FakeHost(log_after_start="@@step servers\n   ERROR That failed in whois\n@@exit 1\n")
    p = build(host, go=True)
    assert p.exit_code == 1 and p.step == "servers"
    assert "   ERROR That failed in whois" in p.lines


def test_fingerprints_match_ssh_keygen():
    # ssh-keygen prints base64 SHA-256 without the "=" padding.
    assert cb.ssh_fingerprint(b"key").startswith("SHA256:") and not cb.ssh_fingerprint(b"key").endswith("=")
    assert cb.keygen_command("ssh-ed25519") == "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"
    assert cb.keygen_command("ecdsa-sha2-nistp256") == "ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub"


# -- the routes -------------------------------------------------------------------------

@pytest.fixture
def fakes(monkeypatch):
    hosts = []

    def shell(host, port, username, password, fingerprint):
        assert password == "rootpw" and fingerprint == FP
        h = FakeHost()
        hosts.append(h)
        return h

    monkeypatch.setattr(route, "presented_host_key", lambda host, port: ("ssh-ed25519", FP))
    monkeypatch.setattr(route, "make_shell", shell)
    monkeypatch.setattr(route, "range_bundle", lambda: b"tarball")
    monkeypatch.setattr(route, "start_thread", lambda target, args, name: target(*args, session_factory=_NoDb))
    monkeypatch.setattr(cb.time, "sleep", lambda s: None)
    route.JOBS.clear()
    return hosts


class _NoDb:
    """The admin log is best effort: a session that fails is fine."""

    def __enter__(self):
        raise RuntimeError("no db in this test")

    def __exit__(self, *a):
        return False


def test_host_key_then_a_build_from_the_admin_page(client, fakes):
    r = client.post("/api/core-builds/host-key", json={"ip": "10.10.35.30"})
    assert r.status_code == 200
    assert r.json() == {"type": "ssh-ed25519", "fingerprint": FP,
                        "check_command": "ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub"}
    r = client.post("/api/core-builds", json={"ip": "10.10.35.30", "password": "rootpw", "fingerprint": FP,
                                              "go": True, "standalone": True, "skip": ["mirror"]})
    assert r.status_code == 202
    job = client.get(f"/api/core-builds/{r.json()['job_id']}").json()
    assert job["state"] == "done" and job["exit_code"] == 0 and job["checks_failed"] == 0
    assert "rootpw" not in str(job)
    assert fakes[0].closed
    listed = client.get("/api/core-builds").json()
    assert listed[0]["id"] == job["id"] and "lines" not in listed[0]


def test_a_changed_key_or_a_required_box_is_refused_before_logging_in(client, fakes):
    r = client.post("/api/core-builds", json={"ip": "10.10.35.30", "password": "rootpw",
                                              "fingerprint": "SHA256:other"})
    assert r.status_code == 409
    r = client.post("/api/core-builds", json={"ip": "10.10.35.30", "password": "rootpw", "fingerprint": FP,
                                              "skip": ["root-a"]})
    assert r.status_code == 422
    r = client.post("/api/core-builds/host-key", json={"ip": "pve-new"})
    assert r.status_code == 422
    assert fakes == []


def test_only_platform_admins(client, auth_as, fakes):
    auth_as(make_user(RoleType.admin))
    assert client.post("/api/core-builds/host-key", json={"ip": "10.10.35.30"}).status_code == 403
    assert client.get("/api/core-builds").status_code == 403


# -- the drive for rangedata -----------------------------------------------------------------

LOGIN = {"ip": "10.10.35.30", "password": "rootpw", "fingerprint": FP}


def test_the_drives_are_shown_before_a_build(client, fakes):
    r = client.post("/api/core-builds/drives", json=LOGIN)
    assert r.status_code == 200
    seen = r.json()
    assert seen["storage"] == "rangedata" and seen["ready"] is False
    assert [(d["device"], d["state"], d["serial"]) for d in seen["drives"]] == [
        ("/dev/sda", "used", "GTA060"), ("/dev/sdb", "old", "22C0A1")]
    assert fakes[0].closed
    assert not any(c.startswith("systemd-run") for c in fakes[0].commands)
    assert client.post("/api/core-builds/drives", json={**LOGIN, "fingerprint": "SHA256:other"}).status_code == 409


def test_an_unreadable_answer_says_what_the_host_said():
    with pytest.raises(BuildError, match="Unknown option: --disks"):
        cb.read_drives("Unknown option: --disks (try --help)\n")


def test_the_drive_and_its_serial_reach_build_core(client, fakes):
    r = client.post("/api/core-builds", json={**LOGIN, "go": True, "data_disk": "/dev/sdb", "erase_disk": "22C0A1"})
    assert r.status_code == 202
    started = next(c for c in fakes[0].commands if c.startswith("systemd-run"))
    assert "--data-disk /dev/sdb --erase-disk 22C0A1" in started


@pytest.mark.parametrize("bad", [
    {"data_disk": "/dev/sdb1"}, {"data_disk": "/dev/sdb; reboot"}, {"erase_disk": "22C0A1"},
    {"data_disk": "/dev/sdb", "erase_disk": "x y"},
])
def test_an_odd_drive_is_refused_before_logging_in(client, fakes, bad):
    assert client.post("/api/core-builds", json={**LOGIN, "go": True, **bad}).status_code == 422
    assert fakes == []


def test_drives_are_for_platform_admins(client, auth_as, fakes):
    auth_as(make_user(RoleType.admin))
    assert client.post("/api/core-builds/drives", json=LOGIN).status_code == 403
