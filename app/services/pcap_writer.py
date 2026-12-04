# app/services/pcap_writer.py
#
# Write packet captures (.pcap) with the Python standard library only.
#
# Why not Scapy: Scapy is GPL-2.0, which may not be allowed inside AGPL-3.0
# code. The classic pcap format is simple enough to write by hand, and doing
# it by hand is a good lesson in what a packet really is.
#
# File layout (classic libpcap, microsecond timestamps, Ethernet):
#   global header: magic, version 2.4, timezone 0, accuracy 0, snaplen, link type 1
#   then for each packet: seconds, microseconds, captured length, real length, bytes
#
# Each packet is built from the outside in: Ethernet header, IPv4 header,
# then a TCP or UDP header with a correct checksum, then the data.
# Wireshark and tcpdump read these files like any real capture.

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass, field

PCAP_MAGIC = 0xA1B2C3D4
LINKTYPE_ETHERNET = 1
SNAPLEN = 65535
ETHERTYPE_IPV4 = 0x0800
PROTO_TCP = 6
PROTO_UDP = 17

# TCP flag bits.
FIN = 0x01
SYN = 0x02
RST = 0x04
PSH = 0x08
ACK = 0x10


def _ip_bytes(address: str) -> bytes:
    return ipaddress.IPv4Address(address).packed


def _mac_bytes(mac: str) -> bytes:
    parts = mac.split(":")
    if len(parts) != 6:
        raise ValueError(f"not a MAC address: {mac}")
    return bytes(int(part, 16) for part in parts)


def checksum(data: bytes) -> int:
    """The Internet checksum (RFC 1071): add 16-bit words, fold the carry, flip the bits."""
    if len(data) % 2 == 1:
        data = data + b"\x00"
    total = 0
    for (word,) in struct.iter_unpack("!H", data):
        total += word
    while total > 0xFFFF:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def ethernet(src_mac: str, dst_mac: str, payload: bytes) -> bytes:
    return _mac_bytes(dst_mac) + _mac_bytes(src_mac) + struct.pack("!H", ETHERTYPE_IPV4) + payload


def ipv4(src: str, dst: str, protocol: int, payload: bytes, ident: int = 0, ttl: int = 64) -> bytes:
    total_length = 20 + len(payload)
    header = struct.pack(
        "!BBHHHBBH4s4s",
        0x45,             # version 4, header length 5 words (20 bytes)
        0,                # type of service
        total_length,
        ident & 0xFFFF,
        0x4000,           # "don't fragment"
        ttl,
        protocol,
        0,                # checksum, filled in below
        _ip_bytes(src),
        _ip_bytes(dst),
    )
    header = header[:10] + struct.pack("!H", checksum(header)) + header[12:]
    return header + payload


def _pseudo_header(src: str, dst: str, protocol: int, length: int) -> bytes:
    # TCP and UDP checksums also cover the two addresses (the "pseudo header").
    return _ip_bytes(src) + _ip_bytes(dst) + struct.pack("!BBH", 0, protocol, length)


def tcp(src: str, dst: str, sport: int, dport: int, seq: int, ack: int, flags: int,
        data: bytes = b"", window: int = 64240) -> bytes:
    header = struct.pack(
        "!HHIIBBHHH",
        sport,
        dport,
        seq & 0xFFFFFFFF,
        ack & 0xFFFFFFFF,
        5 << 4,           # header length 5 words, no options
        flags,
        window,
        0,                # checksum, filled in below
        0,                # urgent pointer
    )
    segment = header + data
    value = checksum(_pseudo_header(src, dst, PROTO_TCP, len(segment)) + segment)
    return segment[:16] + struct.pack("!H", value) + segment[18:]


def udp(src: str, dst: str, sport: int, dport: int, data: bytes) -> bytes:
    length = 8 + len(data)
    datagram = struct.pack("!HHHH", sport, dport, length, 0) + data
    value = checksum(_pseudo_header(src, dst, PROTO_UDP, length) + datagram)
    if value == 0:
        value = 0xFFFF    # 0 means "no checksum" in UDP, so send all ones instead
    return datagram[:6] + struct.pack("!H", value) + datagram[8:]


@dataclass
class Capture:
    """A list of packets with their times. `start` is a Unix time in seconds."""

    start: int
    packets: list[tuple[int, bytes]] = field(default_factory=list)  # (microseconds after start, frame)

    def add(self, offset_us: int, frame: bytes) -> None:
        if offset_us < 0:
            raise ValueError("a packet time must not be before the capture start")
        self.packets.append((offset_us, frame))

    def to_bytes(self) -> bytes:
        out = [struct.pack("<IHHiIII", PCAP_MAGIC, 2, 4, 0, 0, SNAPLEN, LINKTYPE_ETHERNET)]
        for offset_us, frame in sorted(self.packets, key=lambda item: item[0]):
            seconds = self.start + offset_us // 1_000_000
            micros = offset_us % 1_000_000
            out.append(struct.pack("<IIII", seconds, micros, len(frame), len(frame)))
            out.append(frame)
        return b"".join(out)


def read_pcap(data: bytes) -> list[tuple[float, bytes]]:
    """Read a classic pcap back into (time, frame) pairs. Used by tests and checks."""
    magic, major, minor, _, _, _, linktype = struct.unpack_from("<IHHiIII", data, 0)
    if magic != PCAP_MAGIC or (major, minor) != (2, 4) or linktype != LINKTYPE_ETHERNET:
        raise ValueError("not a classic Ethernet pcap file")
    packets = []
    offset = 24
    while offset < len(data):
        seconds, micros, captured, _ = struct.unpack_from("<IIII", data, offset)
        offset += 16
        packets.append((seconds + micros / 1_000_000, data[offset:offset + captured]))
        offset += captured
    return packets
