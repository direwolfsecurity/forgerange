# app/services/learn/pcap/layers.py
#
# Build packets layer by layer, and remember where every field is.
#
# Each builder takes the layer above it (a Built: bytes + fields) and wraps
# it, moving the inner fields along by its own header length. So when a
# frame is finished, every field knows its byte offset in the frame, which
# is what the "show me where" view highlights.
#
# Field names are Wireshark's display filter names (ip.ttl, tcp.srcport).
# "shows" is the value the way tshark prints it with -T fields.
#
# Standard library only.

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass, field

from .trace import Field, mac_bytes

ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_ARP = 0x0806
PROTO_ICMP = 1
PROTO_TCP = 6
PROTO_UDP = 17

FIN, SYN, RST, PSH, ACK = 0x01, 0x02, 0x04, 0x08, 0x10
FLAG_NAMES = ((SYN, "SYN"), (FIN, "FIN"), (RST, "RST"), (PSH, "PSH"), (ACK, "ACK"))


@dataclass
class Built:
    data: bytes
    fields: list[Field] = field(default_factory=list)

    def shifted(self, by: int) -> list[Field]:
        return [Field(f.name, f.offset + by, f.length, f.shows) for f in self.fields]


def raw(data: bytes, fields: list[Field] | None = None) -> Built:
    return Built(data, list(fields or []))


def checksum(data: bytes) -> int:
    """The Internet checksum (RFC 1071): add 16-bit words, fold the carry, flip the bits."""
    if len(data) % 2:
        data += b"\x00"
    total = sum(word for (word,) in struct.iter_unpack("!H", data))
    while total > 0xFFFF:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def _ip(address: str) -> bytes:
    return ipaddress.IPv4Address(address).packed


def ethernet(src_mac: str, dst_mac: str, ethertype: int, inner: Built) -> Built:
    head = mac_bytes(dst_mac) + mac_bytes(src_mac) + struct.pack("!H", ethertype)
    fields = [
        Field("eth.dst", 0, 6, dst_mac),
        Field("eth.src", 6, 6, src_mac),
        Field("eth.type", 12, 2, f"0x{ethertype:04x}"),
    ]
    return Built(head + inner.data, fields + inner.shifted(14))


def ipv4(src: str, dst: str, proto: int, inner: Built, ttl: int = 64, ident: int = 0) -> Built:
    total = 20 + len(inner.data)
    head = struct.pack("!BBHHHBBH4s4s", 0x45, 0, total, ident & 0xFFFF, 0x4000, ttl, proto, 0, _ip(src), _ip(dst))
    head = head[:10] + struct.pack("!H", checksum(head)) + head[12:]
    fields = [
        Field("ip.len", 2, 2, str(total)),
        Field("ip.id", 4, 2, f"0x{ident & 0xFFFF:04x}"),
        Field("ip.ttl", 8, 1, str(ttl)),
        Field("ip.proto", 9, 1, str(proto)),
        Field("ip.src", 12, 4, src),
        Field("ip.dst", 16, 4, dst),
    ]
    return Built(head + inner.data, fields + inner.shifted(20))


def icmp(icmp_type: int, code: int, rest: bytes, inner: Built, extra: list[Field] | None = None) -> Built:
    """rest: the 4 bytes after the checksum (id + sequence for echo)."""
    body = struct.pack("!BBH", icmp_type, code, 0) + rest + inner.data
    body = body[:2] + struct.pack("!H", checksum(body)) + body[4:]
    fields = [Field("icmp.type", 0, 1, str(icmp_type)), Field("icmp.code", 1, 1, str(code))]
    return Built(body, fields + list(extra or []) + inner.shifted(8))


def _pseudo(src: str, dst: str, proto: int, length: int) -> bytes:
    return _ip(src) + _ip(dst) + struct.pack("!BBH", 0, proto, length)


def udp(src: str, dst: str, sport: int, dport: int, inner: Built) -> Built:
    length = 8 + len(inner.data)
    body = struct.pack("!HHHH", sport, dport, length, 0) + inner.data
    value = checksum(_pseudo(src, dst, PROTO_UDP, length) + body) or 0xFFFF
    body = body[:6] + struct.pack("!H", value) + body[8:]
    fields = [
        Field("udp.srcport", 0, 2, str(sport)),
        Field("udp.dstport", 2, 2, str(dport)),
        Field("udp.length", 4, 2, str(length)),
    ]
    return Built(body, fields + inner.shifted(8))


def flag_text(flags: int) -> str:
    return ", ".join(name for bit, name in FLAG_NAMES if flags & bit)


def tcp(src: str, dst: str, sport: int, dport: int, seq: int, ack: int, flags: int, inner: Built,
        window: int = 64240, mss: int | None = None) -> Built:
    options = b""
    if mss is not None:
        options = struct.pack("!BBH", 2, 4, mss)  # MSS option, as a SYN carries
    header_len = 20 + len(options)
    head = struct.pack("!HHIIBBHHH", sport, dport, seq & 0xFFFFFFFF, ack & 0xFFFFFFFF,
                       (header_len // 4) << 4, flags, window, 0, 0) + options
    segment = head + inner.data
    value = checksum(_pseudo(src, dst, PROTO_TCP, len(segment)) + segment)
    segment = segment[:16] + struct.pack("!H", value) + segment[18:]
    fields = [
        Field("tcp.srcport", 0, 2, str(sport)),
        Field("tcp.dstport", 2, 2, str(dport)),
        Field("tcp.seq_raw", 4, 4, str(seq & 0xFFFFFFFF)),
        Field("tcp.ack_raw", 8, 4, str(ack & 0xFFFFFFFF)),
        Field("tcp.flags", 12, 2, f"0x{flags:04x}"),
        Field("tcp.window_size_value", 14, 2, str(window)),
    ]
    if mss is not None:
        fields.append(Field("tcp.options.mss_val", 22, 2, str(mss)))
    if inner.data:
        fields.append(Field("tcp.payload", header_len, len(inner.data), inner.data.hex()))
    return Built(segment, fields + inner.shifted(header_len))


def text_fields(data: bytes, marks: list[tuple[str, str]]) -> list[Field]:
    """Fields for pieces of a text payload: (Wireshark field name, the exact text).
    Each piece must be in the payload; the first match is used."""
    fields = []
    for name, piece in marks:
        if not piece:
            continue
        at = data.find(piece.encode("latin-1"))
        if at < 0:
            raise ValueError(f"{piece!r} is not in the data")
        fields.append(Field(name, at, len(piece.encode("latin-1")), piece))
    return fields
