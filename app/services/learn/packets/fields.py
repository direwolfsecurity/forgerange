# app/services/learn/packets/fields.py
#
# The packet builder's layers and fields: what a student can build.
#
# Every field has an id ("tcp.ack"), a label for students, a kind (how an
# answer is checked) and the Wireshark field name, so the reveal can say
# where to look in a real capture. Authors pick layers and fill in fields;
# they never add new ones (that would be code).
#
# Standard library only. Nothing here imports the rest of ForgeRange, so the
# learn repo can keep a copy (tools/packetkit/) for its checks.

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass

KINDS = ("mac", "ip", "number", "flags", "choice", "text")

TCP_FLAGS = ("SYN", "ACK", "FIN", "RST", "PSH", "URG")


@dataclass(frozen=True)
class FieldDef:
    id: str                 # "tcp.ack"
    label: str              # "Acknowledgment number"
    kind: str               # one of KINDS
    wireshark: str          # "tcp.ack_raw"
    low: int = 0            # numbers: smallest
    high: int = 0           # numbers: biggest
    choices: tuple[str, ...] = ()
    optional: bool = False  # may be left out of a packet (a DNS query has no answer)


@dataclass(frozen=True)
class LayerDef:
    key: str
    name: str
    fields: tuple[FieldDef, ...]


def _num(fid: str, label: str, wireshark: str, high: int) -> FieldDef:
    return FieldDef(fid, label, "number", wireshark, 0, high)


U16 = 65535
U32 = 2**32 - 1

LAYERS: dict[str, LayerDef] = {layer.key: layer for layer in (
    LayerDef("eth", "Ethernet", (
        FieldDef("eth.src", "Source MAC", "mac", "eth.src"),
        FieldDef("eth.dst", "Destination MAC", "mac", "eth.dst"),
        FieldDef("eth.type", "Type", "choice", "eth.type", choices=("IPv4 (0x0800)", "ARP (0x0806)")),
    )),
    LayerDef("arp", "ARP", (
        FieldDef("arp.op", "Opcode", "choice", "arp.opcode", choices=("request (1)", "reply (2)")),
        FieldDef("arp.sender_mac", "Sender MAC", "mac", "arp.src.hw_mac"),
        FieldDef("arp.sender_ip", "Sender IP", "ip", "arp.src.proto_ipv4"),
        FieldDef("arp.target_mac", "Target MAC", "mac", "arp.dst.hw_mac"),
        FieldDef("arp.target_ip", "Target IP", "ip", "arp.dst.proto_ipv4"),
    )),
    LayerDef("ip", "IPv4", (
        FieldDef("ip.src", "Source IP", "ip", "ip.src"),
        FieldDef("ip.dst", "Destination IP", "ip", "ip.dst"),
        _num("ip.ttl", "TTL", "ip.ttl", 255),
        FieldDef("ip.proto", "Protocol", "choice", "ip.proto", choices=("ICMP (1)", "TCP (6)", "UDP (17)")),
    )),
    LayerDef("icmp", "ICMP", (
        FieldDef("icmp.type", "Type", "choice", "icmp.type",
                 choices=("Echo reply (0)", "Destination unreachable (3)", "Echo request (8)", "Time exceeded (11)")),
        _num("icmp.code", "Code", "icmp.code", 255),
        _num("icmp.id", "Identifier", "icmp.ident", U16),
        _num("icmp.seq", "Sequence number", "icmp.seq", U16),
    )),
    LayerDef("tcp", "TCP", (
        _num("tcp.sport", "Source port", "tcp.srcport", U16),
        _num("tcp.dport", "Destination port", "tcp.dstport", U16),
        _num("tcp.seq", "Sequence number", "tcp.seq_raw", U32),
        _num("tcp.ack", "Acknowledgment number", "tcp.ack_raw", U32),
        FieldDef("tcp.flags", "Flags", "flags", "tcp.flags", choices=TCP_FLAGS),
    )),
    LayerDef("udp", "UDP", (
        _num("udp.sport", "Source port", "udp.srcport", U16),
        _num("udp.dport", "Destination port", "udp.dstport", U16),
    )),
    LayerDef("dns", "DNS", (
        _num("dns.id", "Transaction ID", "dns.id", U16),
        FieldDef("dns.qr", "Query or response", "choice", "dns.flags.response", choices=("query (0)", "response (1)")),
        FieldDef("dns.name", "Name asked for", "text", "dns.qry.name"),
        FieldDef("dns.answer", "Answer (address)", "ip", "dns.a", optional=True),
    )),
)}

FIELDS: dict[str, FieldDef] = {f.id: f for layer in LAYERS.values() for f in layer.fields}

# The stacks a packet may have, bottom layer first. ARP has no IP; ICMP,
# TCP and UDP ride on IP; DNS rides on UDP. Ethernet may be left off for a
# puzzle that is only about layer 3 and up.
STACKS = (
    ("eth", "arp"),
    ("eth", "ip", "icmp"), ("eth", "ip", "tcp"), ("eth", "ip", "udp"), ("eth", "ip", "udp", "dns"),
    ("ip", "icmp"), ("ip", "tcp"), ("ip", "udp"), ("ip", "udp", "dns"),
)

# Filled in from the layer above when the author leaves them out.
NEXT_TYPE = {"arp": "ARP (0x0806)", "ip": "IPv4 (0x0800)"}
NEXT_PROTO = {"icmp": "ICMP (1)", "tcp": "TCP (6)", "udp": "UDP (17)"}

MAC_SEPARATORS = re.compile(r"[\s:.\-]")
CHOICE_NUMBER = re.compile(r"\(([^()]*)\)\s*$")


class AnswerFormatError(ValueError):
    """Not even the right shape (not a MAC, not a number). Message is for students."""


def _choice(field: FieldDef, raw: str) -> str:
    """A choice by its label ("reply (2)"), its word ("reply") or its number ("2")."""
    wanted = " ".join(raw.casefold().split())
    for choice in field.choices:
        word = CHOICE_NUMBER.sub("", choice).strip().casefold()
        number = CHOICE_NUMBER.search(choice)
        code = number.group(1).casefold() if number else ""
        options = {choice.casefold(), word, code}
        if code.startswith("0x"):
            options.add(str(int(code, 16)))
        if wanted in options:
            return choice
    raise AnswerFormatError(f"{field.label}: pick one of the choices.")


def _flags(field: FieldDef, raw: str) -> str:
    """Flags in a fixed order, so "ACK, SYN" and "SYN+ACK" are the same."""
    names = {part.upper() for part in re.split(r"[\s,+/|]+", raw) if part}
    names.discard("NONE")
    unknown = names - set(TCP_FLAGS)
    if unknown:
        raise AnswerFormatError(f"{field.label}: {', '.join(sorted(unknown))} is not a TCP flag.")
    return ", ".join(name for name in TCP_FLAGS if name in names) or "none"


def normalize(field: FieldDef, text: object) -> str:
    """A value in one standard form, or AnswerFormatError."""
    raw = str(text if text is not None else "").strip()
    if field.kind == "flags":
        return _flags(field, raw)
    if not raw:
        raise AnswerFormatError(f"{field.label}: fill this box first.")
    if len(raw) > 200:
        raise AnswerFormatError(f"{field.label}: that is too long.")
    if field.kind == "mac":
        digits = MAC_SEPARATORS.sub("", raw).lower()
        if not re.fullmatch(r"[0-9a-f]{12}", digits):
            raise AnswerFormatError(f"{field.label}: that is not a MAC address. It looks like 00:50:56:ab:cd:ef.")
        return ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    if field.kind == "ip":
        try:
            return str(ipaddress.IPv4Address(raw))
        except ValueError as error:
            raise AnswerFormatError(f"{field.label}: that is not an IPv4 address. "
                                    "It looks like 192.168.1.10.") from error
    if field.kind == "number":
        digits = raw.replace(",", "")
        if not digits.isdigit():
            raise AnswerFormatError(f"{field.label}: use a whole number.")
        value = int(digits)
        if not field.low <= value <= field.high:
            raise AnswerFormatError(f"{field.label}: must be from {field.low} to {field.high}.")
        return str(value)
    if field.kind == "choice":
        return _choice(field, raw)
    return " ".join(raw.casefold().split())


def reference() -> dict:
    """Every layer, field and stack, for authors (learn repo
    schema/packet-builder.json) and for the student page."""
    return {
        "layers": [
            {"key": layer.key, "name": layer.name, "fields": [
                {"id": f.id, "label": f.label, "kind": f.kind, "wireshark": f.wireshark,
                 **({"low": f.low, "high": f.high} if f.kind == "number" else {}),
                 **({"choices": list(f.choices)} if f.choices else {}),
                 **({"optional": True} if f.optional else {})}
                for f in layer.fields]}
            for layer in LAYERS.values()
        ],
        "stacks": [list(stack) for stack in STACKS],
    }
