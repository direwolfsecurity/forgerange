# runtime/ssh_adapter.py
#
# D3 of the transform engine (docs/design/transform_engine.md): the ssh service
# adapter and the in-guest firewall, driven through GuestExecutor (the guest
# agent), because a full experience lives on a network the management LAN
# cannot address. Every postcondition is therefore checked INSIDE the guest.
#
# The baseline template ships sshd masked and unconfigured, so ensure_service
# does the whole job: unmask, keep socket activation from overriding Port, write
# a config that wins over every other drop-in, validate it BEFORE restarting,
# start, then verify both the effective config and the real listening sockets.
#
# The firewall is a dedicated nftables table. It never flushes the ruleset, and
# it refuses a ruleset that would block the service's own port.

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from runtime.guest_agent import GuestAgentError

SSHD = "/usr/sbin/sshd"
# Named 00- so it is read first: sshd takes the FIRST value of most keywords
# (Banner), so ours beats any later drop-in (e.g. 50-cloud-init.conf). Port
# values accumulate, which is why the effective config is verified, not assumed.
DROPIN = "/etc/ssh/sshd_config.d/00-forgerange.conf"
BANNER_FILE = "/etc/ssh/forgerange-banner"
NFT_DIR = "/etc/forgerange"
NFT_FILE = "/etc/forgerange/firewall.nft"

_PROTOS = ("tcp", "udp", "icmp")
_ACTIONS = ("allow", "drop")
_HEADER = "# Managed by ForgeRange. Do not edit.\n"


class TransformFailed(RuntimeError):
    """A transform could not be applied or its postcondition did not hold."""

    def __init__(self, step: str, detail: str):
        self.step, self.detail = step, detail
        super().__init__(f"{step}: {detail}")


@dataclass(frozen=True)
class ServiceFacts:
    port: int
    banner: str | None
    listening: tuple[int, ...]


@dataclass(frozen=True)
class FirewallFacts:
    rules: int
    drop_rules: int


# ---------------------------------------------------------------------------
# Pure renderers
# ---------------------------------------------------------------------------

def _check_port(p: Any) -> int:
    if not isinstance(p, int) or isinstance(p, bool) or not 1 <= p <= 65535:
        raise ValueError(f"not a valid port: {p!r}")
    return p


def render_sshd_dropin(port: int, banner_path: str | None) -> str:
    out = f"{_HEADER}Port {_check_port(port)}\n"
    if banner_path:
        out += f"Banner {banner_path}\n"
    return out


def _tcp_verdict(rules: list[dict], port: int) -> str:
    """accept or drop for a tcp packet to `port`: the first matching rule decides."""
    for r in rules:
        if r["proto"] != "tcp":
            continue
        if r["action"] == "allow":
            return "accept"
        if port not in r.get("except_ports", []):
            return "drop"
    return "accept"


def render_nft(rules: list[dict], *, service_ports: list[int]) -> str:
    """The nftables file for a firewall transform. Only our own table is touched."""
    lines = []
    for r in rules:
        if r.get("action") not in _ACTIONS:
            raise ValueError(f"firewall action must be one of {_ACTIONS}: {r.get('action')!r}")
        if r.get("proto") not in _PROTOS:
            raise ValueError(f"firewall proto must be one of {_PROTOS}: {r.get('proto')!r}")
        ports = r.get("except_ports")
        if ports is not None:
            if r["proto"] == "icmp" or r["action"] == "allow":
                raise ValueError("except_ports only applies to a tcp/udp drop rule")
            if not isinstance(ports, list) or not ports:
                raise ValueError("except_ports must be a non-empty list")
            for p in ports:
                _check_port(p)

        proto, action = r["proto"], r["action"]
        verb = "accept" if action == "allow" else "drop"
        if proto == "icmp":
            lines.append(f"meta l4proto {{ icmp, ipv6-icmp }} {verb}")
        elif ports:
            lines.append(f"{proto} dport != {{ {', '.join(str(p) for p in ports)} }} {verb}")
        else:
            lines.append(f"meta l4proto {proto} {verb}")

    for sp in service_ports:
        if _tcp_verdict(rules, _check_port(sp)) == "drop":
            raise ValueError(f"these rules would block the service on port {sp}")

    body = "".join(f"        {l}\n" for l in lines)
    return (
        _HEADER
        + "add table inet forgerange\n"
        + "delete table inet forgerange\n"
        + "table inet forgerange {\n"
        + "    chain input {\n"
        + "        type filter hook input priority 0; policy accept;\n"
        + "        ct state established,related accept\n"
        + '        iifname "lo" accept\n'
        + body
        + "    }\n"
        + "}\n"
    )


def _listening_ports(ss_out: str) -> set[int]:
    ports: set[int] = set()
    for line in ss_out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "LISTEN":
            tail = parts[3].rsplit(":", 1)[-1]
            if tail.isdigit():
                ports.add(int(tail))
    return ports


def _effective(sshd_T: str) -> tuple[list[int], str | None]:
    ports, banner = [], None
    for line in sshd_T.splitlines():
        key, _, val = line.strip().partition(" ")
        if key == "port" and val.isdigit():
            ports.append(int(val))
        elif key == "banner":
            banner = val
    return sorted(ports), banner


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------

class SshAdapter:
    def __init__(
        self,
        executor: Any,
        *,
        sleep: Callable[[float], None] = time.sleep,
        verify_attempts: int = 15,
    ):
        self.ex = executor
        self._sleep = sleep
        self._attempts = verify_attempts

    # -- service --------------------------------------------------------------

    def ensure_service(self, vmid: int, *, port: int, banner: str | None) -> ServiceFacts:
        """Make sshd run on `port` with `banner` (text) shown before login, and
        prove it. Idempotent."""
        banner_path = BANNER_FILE if banner else None
        dropin = render_sshd_dropin(port, banner_path)  # validates the port first

        if self.ex.run(vmid, f"test -x {SSHD}", check=False).exitcode != 0:
            raise TransformFailed("ssh", f"this template has no sshd ({SSHD})")

        self._run(vmid, "ssh", (
            "set -e; systemctl unmask ssh.service; "
            "systemctl disable --now ssh.socket >/dev/null 2>&1 || true"
        ))
        self._run(vmid, "ssh", "ssh-keygen -A")

        try:
            if banner:
                self.ex.write_file(vmid, BANNER_FILE, banner.rstrip("\n") + "\n", mode="0644")
            self.ex.write_file(vmid, DROPIN, dropin, mode="0644")
        except GuestAgentError as e:
            raise TransformFailed("ssh", f"could not write the configuration: {e}") from e

        checked = self.ex.run(vmid, f"mkdir -p /run/sshd && {SSHD} -t", check=False)
        if checked.exitcode != 0:
            raise TransformFailed(
                "ssh", f"sshd rejected the configuration: {(checked.err or checked.out).strip()}"
            )

        restart = self.ex.run(
            vmid,
            "systemctl enable ssh.service >/dev/null 2>&1; systemctl restart ssh.service",
            check=False,
        )
        if restart.exitcode != 0:
            log = self.ex.run(vmid, "journalctl -u ssh -n 10 --no-pager", check=False).out.strip()
            raise TransformFailed(
                "ssh", f"sshd would not start: {(restart.err or restart.out).strip()} {log}".strip()
            )

        listening: set[int] = set()
        for _ in range(self._attempts):
            listening = _listening_ports(self.ex.run(vmid, "ss -ltnH", check=False).out)
            if port in listening:
                break
            self._sleep(1)
        if port not in listening:
            raise TransformFailed(
                "ssh", f"sshd is not listening on {port}; listening ports: {sorted(listening)}"
            )
        if port != 22 and 22 in listening:
            raise TransformFailed("ssh", f"sshd is still listening on 22 as well as {port}")

        eff_ports, eff_banner = _effective(
            self.ex.run(vmid, f"{SSHD} -T | grep -E '^(port|banner) '", check=False).out
        )
        if eff_ports != [port]:
            raise TransformFailed(
                "ssh", f"sshd's effective configuration listens on {eff_ports}, expected [{port}]"
            )
        want = banner_path or "none"
        if (eff_banner or "none") != want:
            raise TransformFailed(
                "ssh", f"sshd's effective banner is {eff_banner!r}, expected {want!r}"
            )

        return ServiceFacts(port=port, banner=banner, listening=tuple(sorted(listening)))

    # -- firewall -------------------------------------------------------------

    def apply_firewall(self, vmid: int, rules: list[dict], *, service_ports: list[int]) -> FirewallFacts:
        """Load `rules` into our own nftables table and prove it. A ruleset that
        would block a service port is refused before the guest is touched."""
        try:
            text = render_nft(rules, service_ports=service_ports)
        except ValueError as e:
            raise TransformFailed("firewall", str(e)) from e

        if self.ex.run(vmid, "command -v nft", check=False).exitcode != 0:
            raise TransformFailed("firewall", "nftables is not installed in this template")

        self._run(vmid, "firewall", f"mkdir -p {NFT_DIR}")
        try:
            self.ex.write_file(vmid, NFT_FILE, text, mode="0600")
        except GuestAgentError as e:
            raise TransformFailed("firewall", f"could not write the ruleset: {e}") from e

        check = self.ex.run(vmid, f"nft -c -f {NFT_FILE}", check=False)
        if check.exitcode != 0:  # never load what nft will not accept
            raise TransformFailed(
                "firewall", f"nft rejected the ruleset: {(check.err or check.out).strip()}"
            )
        self._run(vmid, "firewall", f"nft -f {NFT_FILE}")

        listing = self.ex.run(vmid, "nft list table inet forgerange", check=False)
        drops = sum(1 for l in listing.out.splitlines() if l.strip().endswith("drop"))
        want = sum(1 for r in rules if r["action"] == "drop")
        if listing.exitcode != 0 or drops != want:
            raise TransformFailed(
                "firewall", f"expected {want} drop rule(s) loaded in table inet forgerange, found {drops}"
            )
        return FirewallFacts(rules=len(rules), drop_rules=want)

    # -- helpers --------------------------------------------------------------

    def _run(self, vmid: int, step: str, script: str) -> None:
        r = self.ex.run(vmid, script, check=False)
        if r.timed_out or r.exitcode != 0:
            detail = "timed out" if r.timed_out else (r.err or r.out).strip()
            shown = script if len(script) <= 90 else script[:87] + "..."
            raise TransformFailed(step, f"`{shown}` failed: {detail}")
