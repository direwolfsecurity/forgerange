# runtime/practice_environment.py
#
# Builds a Practice run's environment (app/services/practice/environment.py)
# inside the target VM, through the guest agent, after the lab's own setup and
# before the student gets the console. No extra VMs:
#
#   moved port   nftables sends the new port to the real one and refuses the
#                real one. The service itself is never touched, so this works
#                for any TCP service
#   firewall     the same table drops everything but the moved port and ping
#   neighbors    each one is a network namespace on the target with its own
#                macvlan card, so its own MAC and IP address. From Kali it is
#                another computer on the network
#
# Every step is checked inside the target. A step that fails stops the lab from
# starting, and the teacher sees why.
#
# Needs in the target template: nftables, iproute2, python3 and systemd. The
# range's practice-target has them, and so does every template cloned from it.

from __future__ import annotations

import ipaddress
import secrets
import shlex
from typing import Any

from app.services.practice.environment import NEIGHBOR_KINDS, PORT_FACT

FOLDER = "/etc/forgerange"
RULES_FILE = f"{FOLDER}/environment.nft"
NEIGHBOR_FILE = f"{FOLDER}/neighbor.py"
TABLE = "inet forgerange_lab"
# Proxmox gives its VMs MAC addresses that start like this, so the neighbors
# must too: otherwise nmap's vendor column says which machine is the target.
MAC_PREFIX = "bc:24:11"
LISTEN_WAIT_S = 30

# The neighbors: small servers that answer, but have nothing to find.
NEIGHBOR_SCRIPT = '''\
import socketserver
import sys

PAGE = b"<html><head><title>Welcome</title></head><body><h1>Nothing here yet</h1></body></html>\\n"


class Web(socketserver.StreamRequestHandler):
    server_name = b"lighttpd/1.4.74"

    def handle(self):
        if not self.rfile.readline(4096):
            return
        while self.rfile.readline(4096).strip():
            pass
        self.wfile.write(b"HTTP/1.0 200 OK\\r\\nServer: " + self.server_name + b"\\r\\nContent-Type: text/html\\r\\n"
                         b"Content-Length: " + str(len(PAGE)).encode() + b"\\r\\n\\r\\n" + PAGE)


class Printer(Web):
    server_name = b"CUPS/2.4 IPP/2.1"


class Lines(socketserver.StreamRequestHandler):
    hello = b""
    replies = {}
    other = b""

    def handle(self):
        self.wfile.write(self.hello + b"\\r\\n")
        for _ in range(50):
            line = self.rfile.readline(4096)
            if not line:
                return
            word = line.strip().split(b" ")[0].upper()
            self.wfile.write(self.replies.get(word, self.other) + b"\\r\\n")
            if word == b"QUIT":
                return


class Mail(Lines):
    hello = b"220 mail.lab ESMTP Postfix"
    replies = {b"HELO": b"250 mail.lab", b"EHLO": b"250 mail.lab", b"QUIT": b"221 2.0.0 Bye"}
    other = b"502 5.5.2 Error: command not recognized"


class Ftp(Lines):
    hello = b"220 (vsFTPd 3.0.5)"
    replies = {b"USER": b"331 Please specify the password.", b"PASS": b"530 Login incorrect.", b"QUIT": b"221 Goodbye."}
    other = b"530 Please login with USER and PASS."


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


KINDS = {"web": (80, Web), "mail": (25, Mail), "ftp": (21, Ftp), "printer": (631, Printer)}
port, handler = KINDS[sys.argv[1]]
handler.timeout = 60
Server(("0.0.0.0", port), handler).serve_forever()
'''


class EnvironmentFailed(RuntimeError):
    """The lab's environment could not be built. The message is for the teacher."""


def _port(value: Any, what: str) -> int:
    try:
        port = int(str(value))
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        raise EnvironmentFailed(f"{what} is not a port number: {value!r}")
    return port


def rules_text(*, real_port: int, moved_port: int, firewall: bool) -> str:
    """The nftables file. Loading it again replaces the table; nothing else on the target is touched."""
    if firewall:
        rest = ("        ct state established,related accept\n"
                f"        tcp dport {real_port} ct status dnat accept\n"
                "        meta l4proto { icmp, ipv6-icmp } accept\n"
                "        drop\n")
    else:
        rest = (f"        tcp dport {real_port} ct status dnat accept\n"
                f"        tcp dport {real_port} reject with tcp reset\n")
    return (
        f"table {TABLE}\n"
        f"delete table {TABLE}\n"
        f"table {TABLE} {{\n"
        "    chain moved {\n"
        "        type nat hook prerouting priority dstnat; policy accept;\n"
        f"        tcp dport {moved_port} redirect to :{real_port}\n"
        "    }\n"
        "    chain arriving {\n"
        "        type filter hook input priority filter; policy accept;\n"
        "        iif \"lo\" accept\n"
        f"{rest}"
        "    }\n"
        "}\n"
    )


def neighbor_mac() -> str:
    return MAC_PREFIX + "".join(f":{b:02x}" for b in secrets.token_bytes(3))


def neighbor_script(index: int, kind: str, ip: str, target_ip: str, mac: str) -> str:
    """The shell steps that make one neighbor. The card is found by the target's own address."""
    if kind not in NEIGHBOR_KINDS:
        raise EnvironmentFailed(f"unknown neighbor {kind!r}")
    ipaddress.IPv4Address(ip)
    name = f"net{index}"
    inside = f"ip netns exec {name}"
    return (
        "set -e\n"
        f"card=$(ip -o -4 addr show | awk '$4 ~ /^{target_ip.replace('.', '[.]')}[/]/ {{print $2; exit}}')\n"
        f"[ -n \"$card\" ] || {{ echo 'no network card has {target_ip}' >&2; exit 1; }}\n"
        f"ip netns add {name}\n"
        f"ip link add link \"$card\" name {name} address {mac} type macvlan mode bridge\n"
        f"ip link set {name} netns {name}\n"
        f"{inside} sysctl -qe -w net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1\n"
        f"ip -n {name} link set {name} name eth0\n"
        f"ip -n {name} addr add {ip}/24 dev eth0\n"
        f"ip -n {name} link set lo up\n"
        f"ip -n {name} link set eth0 up\n"
        f"systemd-run --quiet --collect --unit={name}-{kind} {inside} python3 {NEIGHBOR_FILE} {kind}\n"
        f"for i in $(seq 1 20); do [ -n \"$({inside} ss -Hltn)\" ] && exit 0; sleep 0.5; done\n"
        f"echo 'the {kind} neighbor did not start' >&2; exit 1\n"
    )


def build(guest: Any, vmid: int, environment: dict, *, target_ip: str, facts: dict[str, str]) -> dict[str, str]:
    """Build the run's environment on the target. Returns the facts it settles:
    the port the student has to find."""
    named = environment["port"] if isinstance(environment["port"], str) else None
    real_port = _port(facts.get(named) if named else environment["port"], "the service's port")
    moved = environment.get("moved_port")
    if not moved:
        found = real_port
    else:
        found = _port(moved, "the moved port")
        _wait_for_service(guest, vmid, real_port)
        guest.run(vmid, f"install -d -m 700 {FOLDER}")
        guest.write_file(vmid, RULES_FILE,
                         rules_text(real_port=real_port, moved_port=found, firewall=bool(environment.get("firewall"))),
                         mode="0600")
        # Checked before it is loaded, then read back.
        guest.run(vmid, "command -v nft >/dev/null || { echo 'nftables is not in this template' >&2; exit 1; }; "
                        f"nft -c -f {RULES_FILE} && nft -f {RULES_FILE} && "
                        f"nft list table {TABLE} | grep -q 'dport {found} redirect to :{real_port}'")
    neighbors = environment.get("neighbors") or []
    if neighbors:
        guest.write_file(vmid, NEIGHBOR_FILE, NEIGHBOR_SCRIPT, mode="0600")
        for index, neighbor in enumerate(neighbors, start=1):
            guest.run(vmid, neighbor_script(index, neighbor["kind"], neighbor["ip"], target_ip, neighbor_mac()))
    out = {PORT_FACT: str(found)}
    if named:
        out[named] = str(found)
    return out


def _wait_for_service(guest: Any, vmid: int, port: int) -> None:
    script = (f"for i in $(seq 1 {LISTEN_WAIT_S}); do [ -n \"$(ss -Hltn 'sport = :{port}')\" ] && exit 0; sleep 1; done; "
              f"echo {shlex.quote(f'nothing on the target listens on TCP port {port}')} >&2; exit 1")
    guest.run(vmid, script, timeout_s=LISTEN_WAIT_S + 15)
