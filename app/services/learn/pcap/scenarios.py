# app/services/learn/pcap/scenarios.py
#
# A scenario is one kind of traffic (ARP now; TCP, UDP, DNS later). It is
# code in ForgeRange, reviewed like any code. A learn repo pack only picks a
# scenario, sets its options and writes questions about its facts. So a
# teacher (or a teacher's AI) never writes code, and nothing from a content
# zip ever runs on the server.
#
# A scenario says up front:
#   - its options (how much noise, spoofing on or off ...), with limits,
#   - its facts: every value a question may ask about or show, with a kind
#     (mac, ip, number, text) and, if the fact can be pointed at, where it
#     sits in the capture.
#
# build(rng, options) makes the frames and the facts for one try. Same seed,
# same capture: ForgeRange keeps only the seed, never the file.
#
# The list of scenarios is also published for authors:
#   scripts/pcap_scenarios.py  ->  learn repo schema/pcap-scenarios.json

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable

from .trace import Frame

FACT_KINDS = ("mac", "ip", "number", "text")
OPTION_KINDS = ("int", "bool")


class ScenarioError(ValueError):
    """Options that a scenario can't use. Message is for people."""


@dataclass(frozen=True)
class OptionSpec:
    name: str
    kind: str            # "int" or "bool"
    default: int | bool
    about: str
    low: int = 0         # ints only
    high: int = 0        # ints only


@dataclass(frozen=True)
class FactSpec:
    name: str
    kind: str            # "mac", "ip", "number" or "text"
    about: str
    example: str
    needs: str | None = None          # a bool option that must be true for this fact to exist
    choices: tuple[str, ...] = ()     # text facts with a fixed list: shown as multiple choice
    located: bool = True              # True: the fact points at one frame and field


@dataclass(frozen=True)
class Fact:
    value: str
    frame: int | None = None    # frame number (1 = first)
    field: str | None = None    # Wireshark field name in that frame
    filter: str | None = None   # a display filter that finds it


@dataclass
class Generated:
    frames: list[Frame]
    facts: dict[str, Fact]
    options: dict[str, int | bool]


@dataclass(frozen=True)
class Scenario:
    key: str
    version: int        # bump when the same seed would make a different capture
    title: str
    about: str
    options: tuple[OptionSpec, ...]
    facts: tuple[FactSpec, ...]
    build: Callable[[random.Random, dict], tuple[list[Frame], dict[str, Fact]]] = field(repr=False)

    @property
    def tag(self) -> str:
        return f"{self.key}@{self.version}"

    def option(self, name: str) -> OptionSpec | None:
        return next((o for o in self.options if o.name == name), None)

    def fact(self, name: str) -> FactSpec | None:
        return next((f for f in self.facts if f.name == name), None)


def check_options(scenario: Scenario, given: object) -> list[str]:
    """Errors in an exercise's "options" block (empty list = fine).

    An int option is a whole number, or {"min": a, "max": b} for a new
    random number every try. A bool option is true or false.
    """
    if given is None:
        return []
    if not isinstance(given, dict):
        return ["options must be an object"]
    errors: list[str] = []
    for name, value in given.items():
        spec = scenario.option(name)
        if spec is None:
            errors.append(f"options: {scenario.key} has no option {name!r}")
            continue
        if spec.kind == "bool":
            if not isinstance(value, bool):
                errors.append(f"options: {name} must be true or false")
            continue
        if isinstance(value, dict):
            if set(value) != {"min", "max"}:
                errors.append(f"options: {name} range must be {{\"min\": a, \"max\": b}}")
                continue
            low, high = value["min"], value["max"]
        else:
            low = high = value
        for number in (low, high):
            if not isinstance(number, int) or isinstance(number, bool) or not spec.low <= number <= spec.high:
                errors.append(f"options: {name} must be a whole number from {spec.low} to {spec.high}")
                break
        else:
            if low > high:
                errors.append(f"options: {name} min is bigger than max")
    return errors


def resolve_options(scenario: Scenario, given: dict | None, rng: random.Random) -> dict[str, int | bool]:
    """The options for one try: defaults, then the exercise's values, with
    ranges rolled from this try's random generator."""
    errors = check_options(scenario, given)
    if errors:
        raise ScenarioError("; ".join(errors))
    out: dict[str, int | bool] = {}
    for spec in scenario.options:
        value = (given or {}).get(spec.name, spec.default)
        if isinstance(value, dict):
            value = rng.randint(value["min"], value["max"])
        out[spec.name] = value
    return out


def fact_available(spec: FactSpec, options: dict | None) -> bool:
    """Is this fact there for these (exercise) options? A fact that needs a
    bool option is only there when the exercise turns that option on."""
    if spec.needs is None:
        return True
    return (options or {}).get(spec.needs) is True


def manifest(scenarios: dict[str, Scenario]) -> dict:
    """The scenario list for authors (learn repo schema/pcap-scenarios.json)."""
    out = []
    for scenario in scenarios.values():
        out.append({
            "key": scenario.key,
            "version": scenario.version,
            "title": scenario.title,
            "about": scenario.about,
            "options": [
                {"name": o.name, "kind": o.kind, "default": o.default, "about": o.about,
                 **({"min": o.low, "max": o.high} if o.kind == "int" else {})}
                for o in scenario.options
            ],
            "facts": [
                {"name": f.name, "kind": f.kind, "about": f.about, "example": f.example,
                 **({"needs": f.needs} if f.needs else {}),
                 **({"choices": list(f.choices)} if f.choices else {}),
                 "located": f.located}
                for f in scenario.facts
            ],
        })
    from .recipe import reference  # recipe.py builds on this module
    return {"schema": 1, "scenarios": out, "recipe": reference()}
