# app/services/infra/core_build.py
#
# "Build the grey core" (Admin -> Proxmox): run the range repo's
# core/build-core.sh on a Proxmox host, with the host's root password typed
# once (decided 2026-12-13: SSH once with the root password, reuse the tested
# build-core.sh, no rewrite into Proxmox API calls; the API can't run commands
# inside a container, and build-core.sh uses pct exec).
#
#   1. log in over SSH, checking the host key the admin confirmed
#   2. copy a copy of the range repo (a .tar.gz, no git on the host) to
#      /root/direwolf-range and unpack it as release/
#   3. optional: core/standalone-gateway.sh, for a host with no core switch
#   4. start build-core.sh --unattended as its own systemd unit, so it keeps
#      going if ForgeRange restarts or the connection drops
#      A new server has no "rangedata" storage for the mirror's big disk. The
#      admin can pick a spare drive for it (look_at_drives); build-core.sh makes
#      it. A drive that is not empty is erased only with its serial number.
#   5. follow its log (build.log on the host) until the "@@exit N" line
#
# The root password lives in memory for the length of the build only: it is
# never written to the database, a file or a log. If ForgeRange restarts in
# the middle, the build carries on on the host; "Follow a build" with the
# password again picks its log back up.

from __future__ import annotations

import base64
import hashlib
import re
import shlex
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol

WORK_DIR = "/root/direwolf-range"
RELEASE_DIR = f"{WORK_DIR}/release"
BUNDLE_PATH = f"{WORK_DIR}/range.tar.gz"
LOG_PATH = f"{WORK_DIR}/build.log"
PASSWORD_PATH = f"{WORK_DIR}/.container-root-password"
UNIT = "direwolf-core-build"

# build-core.sh's boxes. The first three can't be left out.
BOXES = ("root-a", "root-b", "resolver", "rdns", "ca", "check", "whois", "geoip",
         "mqtt", "mirror", "syslog", "control", "checker")
# Services that live on one of those boxes, and can be left out too: the range's own
# package repo and git.lab (on mirror), portal.lab (on check).
EXTRAS = ("packages", "git", "portal")
REQUIRED = ("root-a", "root-b", "resolver")
SKIPPABLE = tuple(b for b in BOXES if b not in REQUIRED) + EXTRAS
# build-core.sh's steps, in order (build-core.sh --steps).
STEPS = ("preflight", "create", "push", "roots", "resolver", "servers", "names", "keys",
         "tls", "check", "zero")

STORAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
DRIVE_RE = re.compile(r"^/dev/(sd[a-z]+|vd[a-z]+|nvme[0-9]+n[0-9]+)$")
SERIAL_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")      # the /dev name for a drive with no serial
NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
MAX_LINES = 5000
READ_CHUNK = 256 * 1024


class BuildError(RuntimeError):
    """The build stopped. The message says what to do, in plain words."""


class Shell(Protocol):
    """A root shell on the Proxmox host (SSH in real life, a fake in tests)."""

    def run(self, command: str, timeout: int = 600) -> tuple[int, bytes]: ...
    def put(self, data: bytes, path: str, mode: int = 0o600) -> None: ...
    def close(self) -> None: ...


@dataclass
class BuildOptions:
    go: bool = False                    # False = build-core.sh's test mode
    standalone: bool = False            # run standalone-gateway.sh first
    storage: Optional[str] = None       # --storage
    data_disk: Optional[str] = None     # --data-disk: the spare drive that becomes "rangedata"
    erase_disk: Optional[str] = None    # --erase-disk: its serial number, when it is not empty
    skip: list[str] = field(default_factory=list)   # --skip
    container_password: Optional[str] = None        # root password for NEW containers
    follow_only: bool = False           # only follow a build already started

    def check(self) -> None:
        if self.storage is not None and not STORAGE_RE.match(self.storage):
            raise BuildError("The storage name can only have letters, digits, '.', '_' and '-'.")
        if self.data_disk is not None and not DRIVE_RE.match(self.data_disk):
            raise BuildError("The drive must be a whole drive, like /dev/sdb.")
        if self.erase_disk is not None and not (self.data_disk and SERIAL_RE.match(self.erase_disk)):
            raise BuildError("To erase a drive, give the drive and its serial number.")
        for box in self.skip:
            if box not in SKIPPABLE:
                raise BuildError(f"'{box}' can't be left out. Boxes that can: {', '.join(SKIPPABLE)}.")


@dataclass
class Progress:
    """What a build has shown so far. The caller keeps one and reads it while it runs."""

    lines: list[str] = field(default_factory=list)
    step: Optional[str] = None          # the step build-core.sh is on
    steps_done: list[str] = field(default_factory=list)
    checks_failed: Optional[int] = None  # from "@@done checks=N"
    test_mode: bool = False             # "@@done test"
    exit_code: Optional[int] = None     # from "@@exit N"
    # Boxes build-core.sh made or found ("@@asset NAME CTID IP NET"), for the Range inventory.
    assets: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pure helpers (tested on their own)
# ---------------------------------------------------------------------------

def build_core_args(opts: BuildOptions) -> list[str]:
    args = ["--unattended"]
    if opts.go:
        args.append("--go")
    if opts.storage:
        args += ["--storage", opts.storage]
    if opts.data_disk:
        args += ["--data-disk", opts.data_disk]
    if opts.erase_disk:
        args += ["--erase-disk", opts.erase_disk]
    if opts.skip:
        args += ["--skip", ",".join(opts.skip)]
    return args


def start_command(opts: BuildOptions) -> str:
    """The systemd-run line that starts build-core.sh as its own unit."""
    inner = (f"cd {RELEASE_DIR}/core && bash build-core.sh {' '.join(shlex.quote(a) for a in build_core_args(opts))}"
             f" >> {LOG_PATH} 2>&1; echo \"@@exit $?\" >> {LOG_PATH}")
    env = ["--setenv=HOME=/root", "--setenv=LANG=C.UTF-8"]
    if opts.go and opts.container_password:
        env.append(f"--setenv=CORE_ROOT_PASSWORD_FILE={PASSWORD_PATH}")
    return " ".join(["systemd-run", f"--unit={UNIT}", "--collect", "--quiet", *env,
                     "/bin/bash", "-c", shlex.quote(inner)])


def clean_line(raw: str) -> str:
    return ANSI_RE.sub("", raw).replace("\r", "").rstrip()


def read_marker(line: str, progress: Progress) -> bool:
    """Take a "@@..." line into progress. True if it was one (it is not shown)."""
    if not line.startswith("@@"):
        return False
    words = line[2:].split()
    if not words:
        return True
    if words[0] == "step" and len(words) > 1:
        if progress.step and progress.step not in progress.steps_done:
            progress.steps_done.append(progress.step)
        progress.step = words[1]
    elif words[0] == "done":
        if progress.step and progress.step not in progress.steps_done:
            progress.steps_done.append(progress.step)
        progress.step = None
        rest = words[1] if len(words) > 1 else ""
        if rest == "test":
            progress.test_mode = True
        elif rest.startswith("checks="):
            try:
                progress.checks_failed = int(rest.split("=", 1)[1])
            except ValueError:
                pass
    elif words[0] == "asset" and len(words) >= 5:
        box = {"name": words[1], "ctid": words[2], "ip": words[3], "net": words[4]}
        if (NAME_OK.match(box["name"]) and box["ctid"].isdigit() and box["net"] in ("grey", "white")
                and not any(a["ctid"] == box["ctid"] for a in progress.assets)):
            progress.assets.append(box)
    elif words[0] == "exit" and len(words) > 1:
        try:
            progress.exit_code = int(words[1])
        except ValueError:
            progress.exit_code = 1
    return True


def read_drives(output: str) -> dict:
    """What "build-core.sh --disks --unattended" said:
    {"storage": "rangedata", "ready": bool, "drives": [...]}.
    A drive's state: empty | old (not empty, but nothing uses it) | used (off limits)."""
    drives, storage, ready = [], None, False
    for raw in output.splitlines():
        line = clean_line(raw)
        if line.startswith("@@disk "):
            parts = line[len("@@disk "):].split("|", 5)
            if len(parts) == 6 and DRIVE_RE.match(parts[0]) and parts[1].isdigit():
                drives.append({"device": parts[0], "bytes": int(parts[1]), "state": parts[2],
                               "serial": parts[3], "model": parts[4], "note": parts[5]})
        elif line.startswith("@@data-storage "):
            words = line.split()
            storage, ready = words[1], words[-1] == "yes"
    if storage is None:
        said = " ".join(clean_line(t) for t in output.strip().splitlines()[-3:])
        raise BuildError(f"Could not read the drives of this server: {said or 'no answer'}")
    return {"storage": storage, "ready": ready, "drives": drives}


def ssh_fingerprint(key_bytes: bytes) -> str:
    """OpenSSH's SHA256 fingerprint, the way ssh-keygen -lf prints it."""
    digest = hashlib.sha256(key_bytes).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def keygen_command(key_type: str) -> str:
    """The command that shows the same fingerprint on the host itself."""
    short = {"ssh-ed25519": "ed25519", "ssh-rsa": "rsa", "rsa-sha2-256": "rsa",
             "rsa-sha2-512": "rsa"}.get(key_type, "ecdsa" if key_type.startswith("ecdsa") else key_type)
    return f"ssh-keygen -lf /etc/ssh/ssh_host_{short}_key.pub"


# ---------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------

class CoreBuild:
    def __init__(self, shell: Shell, opts: BuildOptions, progress: Progress,
                 bundle: Optional[Callable[[], bytes]] = None,
                 sleep: Callable[[float], None] = time.sleep,
                 poll_seconds: float = 3.0, max_wait_seconds: float = 4 * 3600):
        self.shell = shell
        self.opts = opts
        self.progress = progress
        self.bundle = bundle
        self.sleep = sleep
        self.poll_seconds = poll_seconds
        self.max_wait_seconds = max_wait_seconds
        self._partial = ""

    # -- output --------------------------------------------------------------

    def say(self, text: str) -> None:
        self.progress.lines.append(text)
        if len(self.progress.lines) > MAX_LINES:
            del self.progress.lines[: len(self.progress.lines) - MAX_LINES]

    def _take(self, text: str) -> None:
        """Lines from the host: markers go into progress, the rest are shown."""
        text = self._partial + text
        parts = text.split("\n")
        self._partial = parts.pop()
        for raw in parts:
            line = clean_line(raw)
            if not read_marker(line, self.progress):
                self.say(line)

    def _run(self, command: str, what: str, timeout: int = 600) -> str:
        rc, out = self.shell.run(command, timeout=timeout)
        text = out.decode("utf-8", errors="replace")
        if rc != 0:
            tail = " ".join(clean_line(t) for t in text.strip().splitlines()[-3:])
            raise BuildError(f"{what} failed on the host (exit code {rc}){': ' + tail if tail else ''}")
        return text

    # -- steps ---------------------------------------------------------------

    def run(self) -> Progress:
        self.opts.check()
        self._run("command -v pct >/dev/null && command -v systemd-run >/dev/null",
                  "Checking that this is a Proxmox host")
        running = self.shell.run(f"systemctl is-active --quiet {UNIT}")[0] == 0
        if self.opts.follow_only:
            self._run(f"test -f {LOG_PATH}", f"Looking for a build log ({LOG_PATH}; start a build first)")
            self.say("Following the build on this host" + (" (still running)" if running else ""))
            return self._follow(offset=0)
        if running:
            raise BuildError("A grey core build is already running on this host. Use \"Follow a build\" to watch it.")
        self._send_release()
        if self.opts.standalone:
            self._standalone_gateway()
        return self._start_and_follow()

    def look_at_drives(self) -> dict:
        """The host's drives, as build-core.sh sees them. Changes nothing there but our own folder."""
        self._run("command -v pct >/dev/null && command -v systemd-run >/dev/null",
                  "Checking that this is a Proxmox host")
        if self.shell.run(f"systemctl is-active --quiet {UNIT}")[0] == 0:
            raise BuildError("A grey core build is already running on this host. Use \"Follow a build\" to watch it.")
        self._send_release()
        _, out = self.shell.run(f"cd {RELEASE_DIR}/core && bash build-core.sh --disks --unattended 2>&1", timeout=120)
        return read_drives(out.decode("utf-8", errors="replace"))

    def _send_release(self) -> None:
        if self.bundle is None:
            raise BuildError("No copy of the range repo to send.")
        self.say("Getting the range repo")
        data = self.bundle()
        self._run(f"install -d -m 700 {WORK_DIR}", "Making the work folder")
        self.say(f"Copying it to the host ({len(data) // 1024} KB)")
        self.shell.put(data, BUNDLE_PATH, 0o600)
        self._run(
            f"cd {WORK_DIR} && rm -rf release.new && mkdir release.new"
            f" && tar -xzf {BUNDLE_PATH} -C release.new --strip-components=1"
            f" && test -f release.new/core/build-core.sh"
            f" && rm -rf release && mv release.new release",
            "Unpacking the range repo (is it the range repo?)")
        self.say(f"Unpacked in {RELEASE_DIR}")

    def _standalone_gateway(self) -> None:
        self.say("This host stands in for the core switch (standalone-gateway.sh"
                 + (" --go)" if self.opts.go else ", test mode)"))
        command = f"cd {RELEASE_DIR}/core && bash standalone-gateway.sh" + (" --go" if self.opts.go else "")
        rc, out = self.shell.run(command + " 2>&1", timeout=300)
        self._take(out.decode("utf-8", errors="replace") + "\n")
        if rc != 0:
            raise BuildError(f"standalone-gateway.sh stopped (exit code {rc}): see the lines above.")

    def _start_and_follow(self) -> Progress:
        if self.opts.go and self.opts.container_password:
            self.shell.put((self.opts.container_password + "\n").encode(), PASSWORD_PATH, 0o600)
        self.opts.container_password = None
        self._run(f": > {LOG_PATH} && chmod 600 {LOG_PATH}", "Starting the log")
        self.shell.run(f"systemctl reset-failed {UNIT} 2>/dev/null")
        self.say("Starting build-core.sh " + " ".join(build_core_args(self.opts)))
        self._run(start_command(self.opts), "Starting build-core.sh")
        return self._follow(offset=0)

    def _follow(self, offset: int) -> Progress:
        waited = 0.0
        quiet_polls = 0
        stopped = False
        while True:
            _, out = self.shell.run(f"tail -c +{offset + 1} {LOG_PATH} 2>/dev/null | head -c {READ_CHUNK}")
            if out:
                offset += len(out)
                self._take(out.decode("utf-8", errors="replace"))
                quiet_polls = 0
            if self.progress.exit_code is not None:
                if self._partial:
                    self._take("\n")
                return self.progress
            if len(out) >= READ_CHUNK:
                continue                 # more is waiting: read it now
            if not out:
                if stopped:
                    raise BuildError("The build stopped on the host without finishing (was the host restarted?). "
                                     f"Its log is {LOG_PATH} there.")
                quiet_polls += 1
                # Every so often, check the build is still alive. If it isn't, read the log once
                # more before saying so: it may have finished just after the last read.
                if quiet_polls % 10 == 0 and self.shell.run(f"systemctl is-active --quiet {UNIT}")[0] != 0:
                    stopped = True
                    continue
            if waited >= self.max_wait_seconds:
                raise BuildError("Still not finished after hours: stopped watching. The build may still be "
                                 "running on the host; use \"Follow a build\".")
            self.sleep(self.poll_seconds)
            waited += self.poll_seconds


# ---------------------------------------------------------------------------
# SSH (the real shell)
# ---------------------------------------------------------------------------

def read_host_key(host: str, port: int = 22, timeout: float = 10.0) -> tuple[str, str]:
    """(key type, fingerprint) of the key the host presents, before any password is sent."""
    import paramiko

    transport = paramiko.Transport((host, port))
    try:
        transport.start_client(timeout=timeout)
        key = transport.get_remote_server_key()
        return key.get_name(), ssh_fingerprint(key.asbytes())
    finally:
        transport.close()


class SshShell:
    """Root on the host over SSH, pinned to the host key the admin confirmed."""

    def __init__(self, host: str, port: int, username: str, password: str, fingerprint: str):
        import paramiko

        class Pinned(paramiko.MissingHostKeyPolicy):
            def missing_host_key(self, client, hostname, key):  # noqa: N805 - paramiko's signature
                if ssh_fingerprint(key.asbytes()) != fingerprint:
                    raise BuildError("The host now presents a different SSH key. Check it again.")

        self._client = paramiko.SSHClient()
        self._client.set_missing_host_key_policy(Pinned())
        try:
            self._client.connect(host, port=port, username=username, password=password,
                                 look_for_keys=False, allow_agent=False,
                                 timeout=15, banner_timeout=15, auth_timeout=15)
        except paramiko.AuthenticationException:
            raise BuildError("The host did not take that password. (Is root allowed to log in with a password over SSH?)")
        self._sftp = None

    def run(self, command: str, timeout: int = 600) -> tuple[int, bytes]:
        channel = self._client.get_transport().open_session()
        try:
            channel.set_combine_stderr(True)      # before the command, so no output is split off
            channel.settimeout(timeout)
            channel.exec_command(command)
            chunks = []
            while True:
                data = channel.recv(65536)
                if not data:
                    break
                chunks.append(data)
            return channel.recv_exit_status(), b"".join(chunks)
        finally:
            channel.close()

    def put(self, data: bytes, path: str, mode: int = 0o600) -> None:
        if self._sftp is None:
            self._sftp = self._client.open_sftp()
        with self._sftp.open(path, "wb") as f:
            self._sftp.chmod(path, mode)
            f.write(data)

    def close(self) -> None:
        try:
            if self._sftp is not None:
                self._sftp.close()
        finally:
            self._client.close()
