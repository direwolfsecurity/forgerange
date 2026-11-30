# app/services/pcap_generators.py
#
# Packet-capture generators for the lab renderer (docs/design/lab_renderer.md).
#
# A generator is a plain function:
#     generator(rng, args) -> GeneratedFile(content, answers)
# `rng` is a random.Random seeded for ONE student and ONE file, so the same
# student always gets the same capture and other students get different ones.
# `answers` is what the student must find in the file. It goes in the answer
# key and can be checked like a flag. It is never shown in the handout.
#
# No clock and no global randomness: everything comes from `rng` and `args`.

from __future__ import annotations

import base64
import ipaddress
import random
import struct
from dataclasses import dataclass, field
from typing import Callable

from app.services.pcap_writer import (
    ACK,
    FIN,
    PROTO_TCP,
    PROTO_UDP,
    PSH,
    SYN,
    Capture,
    ethernet,
    ipv4,
    tcp,
    udp,
)

# Every capture starts at the same made-up moment (2026-01-05 09:00:00 UTC),
# so a capture never depends on when it was made.
CAPTURE_START = 1767603600


class GeneratorError(ValueError):
    """A generator was given bad arguments."""


@dataclass(frozen=True)
class GeneratedFile:
    content: bytes
    answers: dict[str, str] = field(default_factory=dict)


# Words for made-up usernames, passwords and host names. Plain, school-safe words.
_FIRST = ["alex", "sam", "jordan", "riley", "casey", "morgan", "taylor", "jamie", "drew", "quinn"]
_WORDS = ["river", "maple", "falcon", "copper", "harbor", "summit", "cobalt", "meadow", "lantern", "granite"]
_HOSTS = ["intranet", "portal", "files", "wiki", "helpdesk", "timesheet", "inventory", "payroll"]
_DECOY_DOMAINS = ["updates.example.com", "news.example.org", "cdn.example.net", "weather.example.com",
                  "mail.example.org", "time.example.net"]


def _mac(rng: random.Random) -> str:
    # 02:... is a "locally administered" MAC, so it can never be a real vendor's.
    return "02:" + ":".join(f"{rng.randrange(256):02x}" for _ in range(5))


def _ip_in(rng: random.Random, network: str) -> str:
    net = ipaddress.IPv4Network(network, strict=False)
    if net.num_addresses < 4:
        raise GeneratorError(f"network {network} is too small")
    return str(net.network_address + rng.randrange(1, net.num_addresses - 1))


def _check_ip(name: str, value: object) -> str:
    if not isinstance(value, str):
        raise GeneratorError(f"'{name}' must be an IPv4 address")
    try:
        ipaddress.IPv4Address(value)
    except ValueError as exc:
        raise GeneratorError(f"'{name}' is not an IPv4 address: {value}") from exc
    return value


def _dns_name(name: str) -> bytes:
    out = b""
    for label in name.split("."):
        out += bytes([len(label)]) + label.encode("ascii")
    return out + b"\x00"


def _dns_query(ident: int, name: str) -> bytes:
    header = struct.pack("!HHHHHH", ident, 0x0100, 1, 0, 0, 0)  # standard query, recursion desired
    return header + _dns_name(name) + struct.pack("!HH", 1, 1)  # type A, class IN


def _dns_answer(ident: int, name: str, address: str) -> bytes:
    header = struct.pack("!HHHHHH", ident, 0x8180, 1, 1, 0, 0)  # response, no error
    question = _dns_name(name) + struct.pack("!HH", 1, 1)
    # 0xC00C points back at the name in the question (DNS name compression).
    answer = struct.pack("!HHHIH", 0xC00C, 1, 1, 300, 4) + ipaddress.IPv4Address(address).packed
    return header + question + answer


class _Conversation:
    """Writes one TCP connection with correct sequence numbers, so
    Wireshark's "Follow TCP Stream" shows it as a whole conversation."""

    def __init__(self, cap: Capture, rng: random.Random, client: tuple[str, str], server: tuple[str, str],
                 sport: int, dport: int, at_us: int):
        self.cap = cap
        self.rng = rng
        self.client_ip, self.client_mac = client
        self.server_ip, self.server_mac = server
        self.sport = sport
        self.dport = dport
        self.t = at_us
        self.c_seq = rng.randrange(1 << 32)
        self.s_seq = rng.randrange(1 << 32)
        self.ident = rng.randrange(1 << 16)

    def _send(self, from_client: bool, flags: int, data: bytes = b"") -> None:
        self.t += self.rng.randrange(200, 4000)
        self.ident += 1
        if from_client:
            seg = tcp(self.client_ip, self.server_ip, self.sport, self.dport, self.c_seq, self.s_seq, flags, data)
            pkt = ipv4(self.client_ip, self.server_ip, PROTO_TCP, seg, self.ident)
            frame = ethernet(self.client_mac, self.server_mac, pkt)
        else:
            seg = tcp(self.server_ip, self.client_ip, self.dport, self.sport, self.s_seq, self.c_seq, flags, data)
            pkt = ipv4(self.server_ip, self.client_ip, PROTO_TCP, seg, self.ident)
            frame = ethernet(self.server_mac, self.client_mac, pkt)
        self.cap.add(self.t, frame)
        # SYN and FIN use up one sequence number; data uses one per byte.
        used = len(data) + (1 if flags & (SYN | FIN) else 0)
        if from_client:
            self.c_seq = (self.c_seq + used) & 0xFFFFFFFF
        else:
            self.s_seq = (self.s_seq + used) & 0xFFFFFFFF

    def open(self) -> None:
        # The client's SYN carries no ACK, so its ack field is 0.
        saved = self.s_seq
        self.s_seq = 0
        self._send(True, SYN)
        self.s_seq = saved
        self._send(False, SYN | ACK)
        self._send(True, ACK)

    def exchange(self, request: bytes, response: bytes) -> None:
        self._send(True, PSH | ACK, request)
        self._send(False, ACK)
        self._send(False, PSH | ACK, response)
        self._send(True, ACK)

    def close(self) -> None:
        self._send(True, FIN | ACK)
        self._send(False, FIN | ACK)
        self._send(True, ACK)


def _http_request(host: str, path: str, auth: str | None) -> bytes:
    lines = [f"GET {path} HTTP/1.1", f"Host: {host}", "User-Agent: Mozilla/5.0 (X11; Linux x86_64)",
             "Accept: text/html"]
    if auth is not None:
        lines.append(f"Authorization: Basic {auth}")
    return ("\r\n".join(lines) + "\r\n\r\n").encode("ascii")


def _http_response(status: str, body: str) -> bytes:
    data = body.encode("ascii")
    head = f"HTTP/1.1 {status}\r\nServer: nginx\r\nContent-Type: text/html\r\nContent-Length: {len(data)}\r\n\r\n"
    return head.encode("ascii") + data


def http_basic_login(rng: random.Random, args: dict) -> GeneratedFile:
    """A user logs in to an internal web site with HTTP Basic auth, among
    ordinary DNS lookups and a page with no login.

    The student must find: the username, the password, and the server's
    address and name. Basic auth is only base64, which is the lesson.

    args (all optional):
      client_ip     the user's address (use the student's own seat IP)
      server_net    network the web server is in (default 10.20.0.0/24)
      dns_ip        the DNS server's address (default 10.20.0.53)
      decoys        how many DNS lookups that are not the answer (default 4, 0..6)
      secret_text   text the logged-in page shows (put a flag here: "{flag_name}")
    """
    allowed = {"client_ip", "server_net", "dns_ip", "decoys", "secret_text"}
    unknown = set(args) - allowed
    if unknown:
        raise GeneratorError(f"http_basic_login: unknown args {sorted(unknown)}")

    client_ip = _check_ip("client_ip", args["client_ip"]) if "client_ip" in args else _ip_in(rng, "10.10.0.0/24")
    server_ip = _ip_in(rng, str(args.get("server_net", "10.20.0.0/24")))
    dns_ip = _check_ip("dns_ip", args.get("dns_ip", "10.20.0.53"))
    decoys = args.get("decoys", 4)
    if not isinstance(decoys, int) or isinstance(decoys, bool) or not 0 <= decoys <= len(_DECOY_DOMAINS):
        raise GeneratorError(f"'decoys' must be a whole number from 0 to {len(_DECOY_DOMAINS)}")
    secret_text = args.get("secret_text", "")
    if not isinstance(secret_text, str) or len(secret_text) > 200 or not secret_text.isprintable() \
            or "<" in secret_text or not secret_text.isascii():
        raise GeneratorError("'secret_text' must be plain printable ASCII text, at most 200 characters")
    if server_ip in (client_ip, dns_ip):
        server_ip = str(ipaddress.IPv4Address(server_ip) + 1)

    username = f"{rng.choice(_FIRST)}.{rng.choice(_WORDS)}"
    password = f"{rng.choice(_WORDS).capitalize()}{rng.randrange(10, 99)}!"
    host = f"{rng.choice(_HOSTS)}.corp.example"

    # One MAC for the client, and one for the router every other address is behind.
    client = (client_ip, _mac(rng))
    router_mac = _mac(rng)
    server = (server_ip, router_mac)

    cap = Capture(start=CAPTURE_START)
    t = rng.randrange(0, 500_000)

    # DNS lookups: the decoys, with the real name somewhere in among them.
    names = rng.sample(_DECOY_DOMAINS, decoys)
    names.insert(rng.randrange(len(names) + 1), host)
    addresses = {}
    for name in names:
        addresses[name] = server_ip if name == host else _ip_in(rng, "198.51.100.0/24")
        ident = rng.randrange(1 << 16)
        sport = rng.randrange(49152, 65535)
        t += rng.randrange(20_000, 900_000)
        query = udp(client_ip, dns_ip, sport, 53, _dns_query(ident, name))
        cap.add(t, ethernet(client[1], router_mac, ipv4(client_ip, dns_ip, PROTO_UDP, query, ident)))
        t += rng.randrange(1_000, 30_000)
        reply = udp(dns_ip, client_ip, 53, sport, _dns_answer(ident, name, addresses[name]))
        cap.add(t, ethernet(router_mac, client[1], ipv4(dns_ip, client_ip, PROTO_UDP, reply, ident)))

    # First visit: no login yet, the server says 401.
    first = _Conversation(cap, rng, client, server, rng.randrange(49152, 65535), 80, t + 50_000)
    first.open()
    first.exchange(_http_request(host, "/", None),
                   _http_response("401 Unauthorized", "<html><body>Please log in.</body></html>"))
    first.close()

    # Second visit: the browser sends the username and password, base64 encoded.
    token = base64.b64encode(f"{username}:{password}".encode("ascii")).decode("ascii")
    second = _Conversation(cap, rng, client, server, rng.randrange(49152, 65535), 80, first.t + 2_000_000)
    second.open()
    second.exchange(_http_request(host, "/", token),
                    _http_response("200 OK", f"<html><body>Welcome back, {username}. {secret_text}</body></html>"))
    second.close()

    answers = {"username": username, "password": password, "server_ip": server_ip, "server_host": host}
    if secret_text:
        answers["secret_text"] = secret_text
    return GeneratedFile(content=cap.to_bytes(), answers=answers)


# The registered generators. A lab names one of these; nothing else can run.
GENERATORS: dict[str, Callable[[random.Random, dict], GeneratedFile]] = {
    "http_basic_login": http_basic_login,
}
