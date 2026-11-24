# app/services/experience_profile.py
#
# The experience-profile descriptor (docs/design/difficulty_and_perspective.md).
#
# One JSON file per experience says, for each Dreyfus level, which environment
# transforms to apply and which instruction text to show. resolve() turns
# (profile, scales, perspective, level) into the exact framing to deploy and a
# snapshot with a content hash, so a session can record precisely what a level
# meant for that run and a later edit to the files never rewrites a report.
#
# Pure: no I/O besides load_json, no database, no provisioning. The engine that
# APPLIES the transforms to a cloned VM is a later piece; the transform names
# here are the contract it will implement.

from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Any

# Must equal app/services/skill_evaluator.DREYFUS_ORDER and the DB CHECK
# constraint (a test guards the drift).
LEVELS = ("novice", "advanced_beginner", "competent", "proficient", "expert")
PERSPECTIVES = ("offensive", "defensive", "investigative")
STEPS = ("1", "2", "3", "4", "5")
AXES = ("instruction", "environment")

# Values an instruction may mention; supplied at provision time.
ALLOWED_VARIABLES = frozenset({"target_ip", "target_host", "network_cidr", "service_port"})

# The registered transform vocabulary: name -> (required params, optional params).
# Each parameter maps to its type. Params named "target" must be a base target id.
_S, _I, _L = str, int, list
TRANSFORMS: dict[str, tuple[dict[str, type], dict[str, type]]] = {
    "service_port": ({"target": _S, "port": _I}, {}),
    "service_banner": ({"target": _S, "banner": _S}, {}),
    "add_hosts": ({"count": _I, "profile": _S}, {"role": _S}),
    "firewall": ({"rules": _L}, {}),
    "noise": ({"kind": _S, "rate": _I}, {}),
}

_VAR = re.compile(r"\{(\w+)\}")


class DescriptorError(ValueError):
    """A descriptor is invalid, or a request does not match what it offers."""


def load_json(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


# ---------------------------------------------------------------------------
# Scales
# ---------------------------------------------------------------------------

def validate_scales(scales: dict) -> None:
    if not isinstance(scales.get("version"), str) or not scales["version"]:
        raise DescriptorError("scales must have a version")
    for axis in AXES:
        steps = (scales.get("axes", {}).get(axis) or {}).get("steps") or {}
        if sorted(steps) != list(STEPS):
            raise DescriptorError(f"{axis} scale must define steps 1-5")
        for k in STEPS:
            if not str((steps[k] or {}).get("definition", "")).strip():
                raise DescriptorError(f"{axis} step {k} needs a written definition")
    levels = scales.get("levels") or {}
    if sorted(levels) != sorted(LEVELS):
        raise DescriptorError(f"scales must define exactly the levels {list(LEVELS)}")
    for lvl, pair in levels.items():
        ok = (
            isinstance(pair, list) and len(pair) == 2
            and all(_is_int(x) and 1 <= x <= 5 for x in pair)
        )
        if not ok:
            raise DescriptorError(
                f"level '{lvl}' must map to [instruction, environment] steps between 1 and 5"
            )


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

def _validate_transform(t: Any, target_ids: set[str]) -> None:
    if not isinstance(t, dict) or "op" not in t:
        raise DescriptorError("each transform must be an object with an 'op'")
    op = t["op"]
    if op not in TRANSFORMS:
        raise DescriptorError(f"unknown transform op '{op}' (known: {sorted(TRANSFORMS)})")
    required, optional = TRANSFORMS[op]
    params = {k: v for k, v in t.items() if k != "op"}
    for name, typ in required.items():
        if name not in params:
            raise DescriptorError(f"transform '{op}' needs '{name}'")
    allowed = {**required, **optional}
    for name, value in params.items():
        if name not in allowed:
            raise DescriptorError(f"transform '{op}' has unexpected parameter '{name}'")
        typ = allowed.get(name)
        if typ is int and not _is_int(value):
            raise DescriptorError(f"transform '{op}' parameter '{name}' must be an integer")
        if typ is not None and typ is not int and not isinstance(value, typ):
            raise DescriptorError(f"transform '{op}' parameter '{name}' must be {typ.__name__}")
    if "target" in params and params["target"] not in target_ids:
        raise DescriptorError(f"transform '{op}' names unknown target '{params['target']}'")
    if op == "add_hosts" and params["count"] < 1:
        raise DescriptorError("transform 'add_hosts' needs a count of at least 1")
    if op == "firewall":
        for rule in params["rules"]:
            if not isinstance(rule, dict):
                raise DescriptorError("each firewall rule must be an object")
            if rule.get("action") not in ("allow", "drop"):
                raise DescriptorError("each firewall rule needs an action of 'allow' or 'drop'")
            if not isinstance(rule.get("proto"), str) or not rule["proto"]:
                raise DescriptorError("each firewall rule needs a proto")
            ports = rule.get("except_ports", [])
            if not isinstance(ports, list) or not all(_is_int(x) for x in ports):
                raise DescriptorError("firewall 'except_ports' must be a list of integers")


def validate_profile(profile: dict, scales: dict) -> None:
    validate_scales(scales)
    for key in ("version", "experience_key", "skill"):
        if not isinstance(profile.get(key), str) or not profile[key]:
            raise DescriptorError(f"profile needs '{key}'")

    targets = (profile.get("base") or {}).get("targets") or []
    target_ids = {t.get("id") for t in targets if isinstance(t, dict)}
    if not target_ids:
        raise DescriptorError("profile base must list at least one target with an id")

    # The runtime names target clones by index (...-target-01, -02), so the ids
    # must be exactly target-01, target-02, ... in order.
    for i, t in enumerate(targets, start=1):
        if t.get("id") != f"target-{i:02d}":
            raise DescriptorError(
                f"base target #{i} must have id 'target-{i:02d}' (found {t.get('id')!r}); "
                "ids are matched to the runtime's clones by position"
            )

    levels = profile.get("levels") or []
    for lvl in levels:
        if lvl not in LEVELS:
            raise DescriptorError(f"unknown level '{lvl}' (levels: {list(LEVELS)})")
    if not levels:
        raise DescriptorError("profile must offer at least one level")

    perspectives = profile.get("perspectives") or {}
    if not perspectives:
        raise DescriptorError("profile must declare at least one perspective")
    for name, spec in perspectives.items():
        if name not in PERSPECTIVES:
            raise DescriptorError(f"unknown perspective '{name}' (known: {list(PERSPECTIVES)})")
        driver = (spec or {}).get("driver")
        if driver:
            raise DescriptorError(
                f"perspective '{name}' needs a driver ('{driver}'), and no drivers "
                "exist yet; only perspectives without one can be offered"
            )

    env_steps = profile.get("environment_steps") or {}
    for step, ops in env_steps.items():
        if not isinstance(ops, list):
            raise DescriptorError(f"environment step {step} must be a list of transforms")
        for t in ops:
            _validate_transform(t, target_ids)
    instructions = profile.get("instructions") or {}
    for name in perspectives:
        if name not in instructions:
            raise DescriptorError(f"perspective '{name}' has no instructions")

    for lvl in levels:
        i_step, e_step = scales["levels"][lvl]
        for s in range(1, e_step + 1):
            if str(s) not in env_steps:
                raise DescriptorError(
                    f"environment step {s} is not defined (needed by level '{lvl}')"
                )
        for name in perspectives:
            ins = instructions[name].get(str(i_step))
            if not ins or not str(ins.get("text", "")).strip():
                raise DescriptorError(
                    f"instruction step {i_step} is not defined for perspective "
                    f"'{name}' (needed by level '{lvl}')"
                )
    for name in perspectives:
        for step, ins in instructions[name].items():
            for var in _VAR.findall(ins.get("text", "")):
                if var not in ALLOWED_VARIABLES:
                    raise DescriptorError(
                        f"instruction step {step} ({name}) uses unknown variable "
                        f"'{{{var}}}' (allowed: {sorted(ALLOWED_VARIABLES)})"
                    )


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------

def resolve(profile: dict, scales: dict, *, perspective: str, level: str) -> dict:
    """The exact framing to deploy for (perspective, level), as a JSON-safe
    snapshot with a content hash. Deterministic; never mutates its inputs."""
    validate_profile(profile, scales)

    if level not in LEVELS:
        raise DescriptorError(f"level '{level}' is not a Dreyfus level (levels: {list(LEVELS)})")
    if level not in profile["levels"]:
        raise DescriptorError(
            f"this experience does not offer level '{level}' (offers: {profile['levels']})"
        )
    offered = sorted(profile["perspectives"])
    if perspective not in profile["perspectives"]:
        raise DescriptorError(
            f"this experience does not offer perspective '{perspective}' "
            f"(offers: {', '.join(offered)})"
        )

    i_step, e_step = scales["levels"][level]
    transforms: list[dict] = []
    for s in range(1, e_step + 1):
        transforms.extend(copy.deepcopy(profile["environment_steps"][str(s)]))

    _check_reachable(transforms, level)

    instruction = copy.deepcopy(profile["instructions"][perspective][str(i_step)])
    instruction.setdefault("hints", False)

    snapshot = {
        "experience_key": profile["experience_key"],
        "skill": profile["skill"],
        "perspective": perspective,
        "level": level,
        "instruction_level": i_step,
        "environment_level": e_step,
        "instruction_definition": scales["axes"]["instruction"]["steps"][str(i_step)]["definition"],
        "environment_definition": scales["axes"]["environment"]["steps"][str(e_step)]["definition"],
        "transforms": transforms,
        "instruction": instruction,
        "scales_version": scales["version"],
        "profile_version": profile["version"],
    }
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    snapshot["descriptor_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    return snapshot


def _check_reachable(transforms: list[dict], level: str) -> None:
    """The final firewall must still let the final service port through.

    Transforms apply in order: a later service_port for a target replaces an
    earlier one, and a later firewall replaces any earlier firewall. A level
    whose firewall would block its own target is a broken descriptor, not a hard
    level, so it is refused when resolved.
    """
    ports: dict[str, int] = {}
    rules: list[dict] | None = None
    for t in transforms:
        if t["op"] == "service_port":
            ports[t["target"]] = t["port"]
        elif t["op"] == "firewall":
            rules = t["rules"]
    for target, port in ports.items():
        for rule in rules or []:
            if (
                rule["action"] == "drop"
                and rule["proto"] == "tcp"
                and port not in rule.get("except_ports", [])
            ):
                raise DescriptorError(
                    f"at level '{level}' the firewall would block {target}'s service on "
                    f"port {port}; a later 'firewall' transform replaces an earlier one, "
                    "so add one that allows it"
                )


def render_instruction(instruction: dict, variables: dict[str, str]) -> str:
    """Fill the instruction text with deployed values. A missing value is an
    error: a learner must never see a literal '{target_ip}'."""
    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in variables:
            raise DescriptorError(f"no value supplied for '{{{name}}}'")
        return str(variables[name])

    return _VAR.sub(sub, instruction["text"])
