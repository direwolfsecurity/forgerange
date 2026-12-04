# app/services/learn/netmap/model.py
#
# Shared pieces of the network map engine: limits, device kinds, the grid
# the map is drawn on, and the Fact a question can ask about.

from __future__ import annotations

import re
from dataclasses import dataclass, field

VERSION = 1          # bump when the same seed would make a different map
TAG = f"netmap@{VERSION}"

# The map is a grid of cells, 12 across and 8 down. A device sits in one
# cell ("at": [column, row], counted from 0). A zone covers a rectangle of
# cells ("area": [column, row, width, height]).
COLS = 12
ROWS = 8

DEVICE_KINDS = ("internet", "router", "firewall", "switch", "wireless", "server", "pc", "laptop",
                "printer", "iot")
# Kinds that move traffic between networks: they can be a default gateway.
ROUTING_KINDS = ("router", "firewall")

FACT_KINDS = ("ip", "cidr", "number", "text", "device")

MODES = ("read", "build")

MAX_VALUES = 20
MAX_ZONES = 8
MAX_NETWORKS = 12
MAX_DEVICES = 40
MAX_PORTS = 6
MAX_LINKS = 80
MAX_QUESTIONS = 30
MAX_PARTS = 24
MAX_GOALS = 20
MAX_TRIES = 2
DEFAULT_CHECKS = 3
MAX_CHECKS = 5

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
HTML_TAG = re.compile(r"<\s*[A-Za-z!/]")
# {team} in a name or address; {pc2.ip} in a question.
VALUE_SLOT = re.compile(r"\{([a-z][a-z0-9_]*)\}")
FACT_SLOT = re.compile(r"\{([a-z0-9][a-z0-9_-]*(?:\.[a-z0-9][a-z0-9_-]*){0,2})\}")


class MapError(ValueError):
    """A map that can't be made (for this try, or ever). Message is for people."""


@dataclass(frozen=True)
class Fact:
    """One thing a question can ask about or show, for one try.

    value is what an answer is compared with; text is what a question
    shows. They differ only for devices (value = device id, text = name).
    """
    value: str
    kind: str                               # ip, cidr, number, text, device
    text: str = ""
    choices: tuple[str, ...] = ()           # text facts with a fixed list (zones)

    @property
    def shown(self) -> str:
        return self.text or self.value


@dataclass
class Port:
    net: str
    ip: str
    prefix: int
    hidden: bool = False


@dataclass
class Device:
    id: str
    kind: str
    name: str
    at: tuple[int, int]
    zone: str | None = None
    ports: list[Port] = field(default_factory=list)
    you: bool = False


@dataclass
class Made:
    """One try of a read map: every value rolled, every address picked."""
    values: dict[str, str]
    networks: dict[str, dict]               # id -> {name, cidr, ...}
    devices: list[Device]
    facts: dict[str, Fact]


def text_errors(value, name: str, low: int, high: int, errors: list[str], where: str,
                required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")
    elif HTML_TAG.search(value):
        errors.append(f"{where}: {name} has an HTML tag; use plain text")


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def cell_ok(at) -> bool:
    return (isinstance(at, list) and len(at) == 2 and all(is_int(v) for v in at)
            and 0 <= at[0] < COLS and 0 <= at[1] < ROWS)


def zone_at(zones: list[dict], at: tuple[int, int]) -> str | None:
    """The zone whose area holds this cell (None = no zone)."""
    col, row = at
    for zone in zones:
        c, r, w, h = zone["area"]
        if c <= col < c + w and r <= row < r + h:
            return zone["id"]
    return None
