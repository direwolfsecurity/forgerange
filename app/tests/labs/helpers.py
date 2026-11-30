# Helpers for the lab renderer tests. Imported explicitly (conftest is fixtures only).

import struct
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_LAB = REPO_ROOT / "config" / "labs" / "pcap_basic_auth"
SCALES = REPO_ROOT / "config" / "difficulty" / "scales.json"
SECRET = b"test-secret-0123456789"


def tcp_segments(frames):
    """(src, dst, sport, dport, seq, ack, flags, data) for each TCP frame."""
    out = []
    for frame in frames:
        ip = frame[14:]
        if ip[9] != 6:
            continue
        header_len = (ip[0] & 0x0F) * 4
        src = ".".join(str(b) for b in ip[12:16])
        dst = ".".join(str(b) for b in ip[16:20])
        seg = ip[header_len:]
        sport, dport, seq, ack, offset, flags = struct.unpack("!HHIIBB", seg[:14])
        data = seg[(offset >> 4) * 4:]
        out.append((src, dst, sport, dport, seq, ack, flags, data))
    return out
