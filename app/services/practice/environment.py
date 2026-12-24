# app/services/practice/environment.py
#
# The environment half of a Practice level (docs/design/practice_environment.md).
# A level sets the instructions (lab.py, the markup) AND, when the lab opts in,
# what the student is up against:
#
#   1 Novice      one target, normal port
#   3 Competent   the service answers on another port; the normal port is closed
#   5 Expert      moved port, a firewall that drops everything else, and a few
#                 other machines; the page does not show the target's address
#
# A lab opts in with one entry in lab.json:
#
#   "environment": {"machine": "target", "port": 22, "neighbors": ["web", "mail", "printer"]}
#
#   port        the service's normal TCP port, or the name of the run-facts fact
#               that holds it (a lab that picks its service when it starts)
#   neighbors   optional: the other machines at Expert. Pick kinds that can't be
#               mistaken for the target
#
# A lab without the entry changes only its instructions, at every level.
#
# The port a student must find is the run's fact "port" at every level, so a
# question asks for it with "fact": "port", never with a fixed answer.
#
# Pure functions, no I/O: the choice is made at Play and kept in the run's plan
# (never sent to a browser). runtime/practice_environment.py builds it.

from __future__ import annotations

import secrets
from typing import Any

COMPETENT, EXPERT = 3, 5
PORT_FACT = "port"

ENVIRONMENT_KEYS = {"machine", "port", "neighbors"}
NEIGHBOR_KINDS = ("web", "mail", "ftp", "printer")
MAX_NEIGHBORS = 3

# Where a moved service can go. Every one is among the 1,000 TCP ports nmap
# checks by default: with the firewall on, scanning all 65,535 takes more than
# four minutes. 9100-9107 are left out, because nmap -sV skips printer ports.
MOVED_PORTS = (
    1234, 2002, 2121, 2222, 3030, 3333, 4242, 4567, 5050, 6565, 7070, 7777, 8022, 8042, 8181, 8222, 8333, 8383,
    8600, 8888, 9009, 9090, 9415, 9500, 9876, 9999, 10010, 10778, 11111, 12345, 13456, 15000, 16080, 18040, 19283,
    20222, 24444, 30000, 32768, 40193, 50500, 55555, 60443, 61532, 64680, 65000,
)

# Neighbors get a host number here: away from the attacker (.10) and the targets (.50 to .54).
NEIGHBOR_HOSTS = tuple(range(20, 45)) + tuple(range(60, 200))


def check_environment(value: Any, *, targets: set[str], facts: set[str], errors: list[str], where: str) -> dict | None:
    """The checked "environment" entry of a lab.json, or None (absent or wrong)."""
    if value is None:
        return None
    spot = f"{where} environment"
    if not isinstance(value, dict):
        errors.append(f"{spot}: must be an object with machine and port")
        return None
    before = len(errors)
    extra = set(value) - ENVIRONMENT_KEYS
    if extra:
        errors.append(f"{spot}: unknown fields {sorted(extra)}")
    machine = value.get("machine")
    if machine not in targets:
        errors.append(f"{spot}: machine must be one of the targets ({', '.join(sorted(targets))})")
    port = value.get("port")
    if isinstance(port, str):
        if port not in facts:
            errors.append(f"{spot}: port {port!r} is not a fact from a run-facts step")
    elif isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        errors.append(f"{spot}: port must be the service's normal TCP port, or the name of a run-facts fact")
    elif PORT_FACT in facts:
        errors.append(f"{spot}: a run-facts step already makes the fact port, so give \"port\": \"port\" here")
    neighbors = value.get("neighbors", [])
    if (not isinstance(neighbors, list) or len(neighbors) > MAX_NEIGHBORS
            or not all(kind in NEIGHBOR_KINDS for kind in neighbors if isinstance(kind, str))
            or not all(isinstance(kind, str) for kind in neighbors)):
        errors.append(f"{spot}: neighbors must be a list of up to {MAX_NEIGHBORS} of {', '.join(NEIGHBOR_KINDS)}")
    if len(errors) > before:
        return None
    return {"machine": machine, "port": port, "neighbors": list(neighbors)}


def resolve(environment: dict | None, level: int, *, network_prefix: str = "10.13.13.",
            rng: secrets.SystemRandom | None = None) -> dict | None:
    """What one run gets at this level: every random choice made, ready to build.
    None when the lab has no environment entry (instructions only)."""
    if not environment:
        return None
    rng = rng or secrets.SystemRandom()
    out = {"machine": environment["machine"], "port": environment["port"],
           "moved_port": None, "firewall": False, "neighbors": []}
    if level >= COMPETENT:
        out["moved_port"] = rng.choice([p for p in MOVED_PORTS if p != environment["port"]])
    if level >= EXPERT:
        out["firewall"] = True
        kinds = environment.get("neighbors") or []
        hosts = rng.sample(NEIGHBOR_HOSTS, len(kinds))
        out["neighbors"] = [{"kind": kind, "ip": f"{network_prefix}{host}"} for kind, host in zip(kinds, hosts)]
    return out


def hides_target(environment: dict | None, level: int) -> bool:
    """At Expert, finding the target is part of the lab."""
    return bool(environment) and level >= EXPERT


def neighbor_addresses(plan: dict | None) -> list[str]:
    return [n["ip"] for n in ((plan or {}).get("environment") or {}).get("neighbors") or []]


def _machines(count: int) -> str:
    return f"{count} other machine{'s' if count != 1 else ''}"


def describe_level(environment: dict | None, level: int) -> str:
    """One line for the level picker: what the student is up against. "" when nothing changes."""
    if not environment or level < COMPETENT:
        return ""
    if level < EXPERT:
        return "The service is not on its normal port."
    count = len(environment.get("neighbors") or [])
    others = f" There {'is' if count == 1 else 'are'} {_machines(count)} on the network." if count else ""
    return ("The service is not on its normal port, and a firewall drops everything else." + others
            + " You have to find the target's address. A firewalled machine can look like it is down when it is not.")


def describe_run(plan: dict | None, *, for_teacher: bool = False) -> str:
    """What a run was played against, for results and logs. Runs from before
    environments existed, and labs that don't use one, are "Instructions only".
    Only the teacher sees the port: it is an answer."""
    environment = (plan or {}).get("environment")
    if not environment:
        return "Instructions only"
    parts = []
    if environment.get("moved_port"):
        parts.append(f"moved to port {environment['moved_port']}" if for_teacher else "moved port")
    if environment.get("firewall"):
        parts.append("firewall")
    if environment.get("neighbors"):
        parts.append(_machines(len(environment["neighbors"])))
    if not parts:
        return "Normal port"
    text = ", ".join(parts)
    return text[0].upper() + text[1:]


def statement_context(plan: dict | None) -> dict:
    """The environment as xAPI context: what was deployed, not the port itself."""
    environment = (plan or {}).get("environment")
    if not environment:
        return {"environment": None}
    return {"environment": {"moved_port": bool(environment.get("moved_port")),
                            "firewall": bool(environment.get("firewall")),
                            "neighbors": len(environment.get("neighbors") or [])}}
