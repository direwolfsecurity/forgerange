"""Write and read classic .pcap files (Ethernet, microsecond times).

Standard library only, so this whole folder can also be copied into the
learn repo (tools/pcapkit/) for authors to try their exercises.

File layout: a 24-byte global header (magic, version 2.4, timezone 0,
accuracy 0, snap length, link type 1 = Ethernet), then for each packet:
seconds, microseconds, captured length, real length, and the bytes.
"""

from __future__ import annotations

import struct

PCAP_MAGIC = 0xA1B2C3D4
LINKTYPE_ETHERNET = 1
SNAPLEN = 65535


def write_pcap(start: int, packets: list[tuple[int, bytes]]) -> bytes:
    """packets: (microseconds after start, frame), in any order."""
    out = [struct.pack("<IHHiIII", PCAP_MAGIC, 2, 4, 0, 0, SNAPLEN, LINKTYPE_ETHERNET)]
    for offset_us, frame in sorted(packets, key=lambda item: item[0]):
        seconds = start + offset_us // 1_000_000
        out.append(struct.pack("<IIII", seconds, offset_us % 1_000_000, len(frame), len(frame)))
        out.append(frame)
    return b"".join(out)


def read_pcap(data: bytes) -> list[tuple[float, bytes]]:
    """(time, frame) pairs from a classic Ethernet pcap. Used by tests and checks."""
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
