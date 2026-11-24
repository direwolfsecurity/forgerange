# runtime/guest_agent.py
#
# D2 of the transform engine (docs/design/transform_engine.md): the one place
# that talks to qemu-guest-agent. Wait for the agent, wait for boot to settle,
# run a script, write and verify a file. The ssh adapter and every other
# in-guest step go through this, so they can be tested against a fake.
#
# Why only the agent: a full experience lives on an isolated network the
# management LAN cannot address, so the virtio channel is the only way in. That
# also means nothing here can verify from outside the guest: callers check
# postconditions with run().
#
# Timing is injected (sleep, clock) so tests never actually wait.

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Callable

# The agent caps file-write at roughly 60 KB (play_and_evidence.md 2.2).
MAX_FILE_BYTES = 60_000

_ABS_PATH = re.compile(r"^/[A-Za-z0-9_./@:+-]+$")
_MODE = re.compile(r"^[0-7]{3,4}$")
_CLOUD_STATUS = re.compile(r"status:\s*(\w+)")


class GuestAgentError(RuntimeError):
    """Any failure talking to the guest agent, as one uniform type."""


class AgentNotReady(GuestAgentError):
    pass


class GuestCommandFailed(GuestAgentError):
    def __init__(self, message: str, result: "ExecResult"):
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class ExecResult:
    exitcode: int | None  # None when it timed out
    out: str
    err: str
    timed_out: bool


@dataclass(frozen=True)
class Settle:
    """Where boot stands. state: done | error | disabled | absent | timeout | unknown.

    A cloud-init `error` is reported, never raised: it can be as harmless as a
    DHCP-less bridge, and the transforms' own postconditions are what decide.
    """

    state: str
    detail: str


class GuestExecutor:
    def __init__(
        self,
        client: Any,
        *,
        node_hostname: str,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        poll_interval_s: float = 1.0,
    ):
        self.client = client
        self.node = node_hostname
        self._sleep, self._clock, self._poll = sleep, clock, poll_interval_s

    # -- agent ----------------------------------------------------------------

    def wait_for_agent(self, vmid: int, *, timeout_s: float = 240) -> None:
        """Block until the agent answers. It can take over two minutes after
        start (measured on pve18), so the default is generous."""
        deadline = self._clock() + timeout_s
        last: Exception | None = None
        while True:
            try:
                self.client.get_guest_network_interfaces(vmid, node_hostname=self.node)
                return
            except Exception as e:  # noqa: BLE001 - the client raises its own types
                last = e
            if self._clock() >= deadline:
                raise AgentNotReady(
                    f"The guest agent on VM {vmid} did not respond within {timeout_s:.0f}s "
                    f"(last error: {last}). Is qemu-guest-agent installed in the template "
                    "and is the 'agent' option enabled on the VM?"
                )
            self._sleep(self._poll)

    def wait_until_settled(self, vmid: int, *, timeout_s: float = 300) -> Settle:
        """The agent answers before boot has finished (cloud-init was still
        running at ~128 s on pve18). Wait for cloud-init to reach a terminal
        state, bounded."""
        script = (
            "if ! command -v cloud-init >/dev/null 2>&1; then echo absent; exit 0; fi; "
            "cloud-init status --wait 2>&1; exit 0"
        )
        r = self.run(vmid, script, timeout_s=timeout_s, check=False)
        if r.timed_out:
            return Settle("timeout", f"boot had not settled after {timeout_s:.0f}s")
        if "absent" in r.out:
            return Settle("absent", "no cloud-init in this guest")
        m = _CLOUD_STATUS.search(r.out)
        if m:
            return Settle(m.group(1), r.out.strip())
        return Settle("unknown", r.out.strip())

    # -- commands -------------------------------------------------------------

    def run(self, vmid: int, script: str, *, timeout_s: float = 30, check: bool = True) -> ExecResult:
        """Run a script with `bash -c`. With check=True a nonzero exit or a
        timeout raises GuestCommandFailed carrying the result."""
        try:
            pid = self.client.guest_exec(vmid, ["/bin/bash", "-c", script], node_hostname=self.node)
        except Exception as e:  # noqa: BLE001
            raise GuestAgentError(f"agent call failed on VM {vmid}: {e}") from e

        deadline = self._clock() + timeout_s
        while True:
            try:
                st = self.client.guest_exec_status(vmid, pid, node_hostname=self.node)
            except Exception as e:  # noqa: BLE001
                raise GuestAgentError(f"agent call failed on VM {vmid}: {e}") from e
            if st.get("exited"):
                result = ExecResult(
                    exitcode=st.get("exitcode"),
                    out=st.get("out-data") or "",
                    err=st.get("err-data") or "",
                    timed_out=False,
                )
                break
            if self._clock() >= deadline:
                result = ExecResult(exitcode=None, out="", err="", timed_out=True)
                break
            self._sleep(self._poll)

        if check:
            if result.timed_out:
                raise GuestCommandFailed(
                    f"command timed out after {timeout_s:.0f}s on VM {vmid}", result
                )
            if result.exitcode != 0:
                detail = (result.err or result.out).strip()[:300]
                raise GuestCommandFailed(
                    f"command failed on VM {vmid} (exit {result.exitcode}): {detail}", result
                )
        return result

    # -- files ----------------------------------------------------------------

    def write_file(self, vmid: int, path: str, content: str, *, mode: str | None = None) -> None:
        """Write a file in the guest, verify it by reading it back, then apply
        the mode. Validated before the guest is touched."""
        if not _ABS_PATH.match(path):
            raise ValueError(f"unsafe or relative guest path: {path!r}")
        if mode is not None and not _MODE.match(mode):
            raise ValueError(f"mode must be octal like '0640', got {mode!r}")
        if len(content.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError(f"file exceeds the agent's {MAX_FILE_BYTES}-byte write limit")

        try:
            self.client.guest_file_write(vmid, path, content, node_hostname=self.node)
            back = self.client.guest_file_read(vmid, path, node_hostname=self.node)
        except Exception as e:  # noqa: BLE001
            raise GuestAgentError(f"file write failed on VM {vmid} ({path}): {e}") from e
        if back != content:
            raise GuestAgentError(
                f"{path} on VM {vmid} did not read back identically after writing"
            )
        if mode is not None:
            self.run(vmid, f"chmod {mode} {path}")

    def read_file(self, vmid: int, path: str) -> str:
        if not _ABS_PATH.match(path):
            raise ValueError(f"unsafe or relative guest path: {path!r}")
        try:
            return self.client.guest_file_read(vmid, path, node_hostname=self.node)
        except Exception as e:  # noqa: BLE001
            raise GuestAgentError(f"file read failed on VM {vmid} ({path}): {e}") from e
