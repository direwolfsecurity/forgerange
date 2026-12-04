# app/services/learn/pcap/trace.py
#
# A capture that remembers what is where.
#
# Each frame keeps its bytes AND a list of the fields inside it: the
# Wireshark field name, where it starts, how long it is, and what it says.
# That is what lets a question show a student exactly where its answer sits
# ("frame 7, arp.src.hw_mac, bytes 22 to 27").
#
# The file itself is written by app/services/pcap_writer.py (stdlib only).

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.pcap_writer import Capture

# Every capture starts at the same made-up moment (2026-01-05 09:00:00 UTC),
# so a capture never depends on when it was made.
CAPTURE_START = 1767603600

BROADCAST_MAC = "ff:ff:ff:ff:ff:ff"


@dataclass(frozen=True)
class Field:
    name: str      # Wireshark display filter field, like "arp.src.hw_mac"
    offset: int    # first byte, counted from the start of the frame
    length: int    # how many bytes
    shows: str     # what the field says, as Wireshark would show it


@dataclass
class Frame:
    number: int          # 1, 2, 3 ... like Wireshark's "No." column
    time_us: int         # microseconds after the capture started
    data: bytes
    source: str          # the "Source" column
    destination: str     # the "Destination" column
    protocol: str        # the "Protocol" column
    info: str            # the "Info" column
    fields: list[Field] = field(default_factory=list)

    def find(self, name: str) -> Field:
        for item in self.fields:
            if item.name == name:
                return item
        raise KeyError(f"frame {self.number} has no field {name}")


class Trace:
    """Frames added in any time order; numbered by time when finished."""

    def __init__(self) -> None:
        self._frames: list[Frame] = []
        self._done = False

    def add(self, frame: Frame) -> Frame:
        if self._done:
            raise RuntimeError("this trace is finished")
        self._frames.append(frame)
        return frame

    def finish(self) -> list[Frame]:
        """Sort by time and number the frames 1, 2, 3 ..."""
        self._frames.sort(key=lambda f: f.time_us)
        for index, frame in enumerate(self._frames, start=1):
            frame.number = index
        self._done = True
        return self._frames


def mac_text(raw: bytes) -> str:
    return ":".join(f"{b:02x}" for b in raw)


def mac_bytes(mac: str) -> bytes:
    parts = mac.split(":")
    if len(parts) != 6:
        raise ValueError(f"not a MAC address: {mac}")
    return bytes(int(part, 16) for part in parts)


def pcap_bytes(frames: list[Frame]) -> bytes:
    capture = Capture(start=CAPTURE_START)
    for frame in frames:
        capture.add(frame.time_us, frame.data)
    return capture.to_bytes()
