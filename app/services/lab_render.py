# app/services/lab_render.py
#
# The lab renderer (docs/design/lab_renderer.md).
#
# A lab is a folder in git with two files:
#   lab.json  the descriptor: variables and where each comes from, flags, files
#   lab.md    the handout in Markdown, with {placeholders} and step blocks
#
# render() turns one lab into ONE student's copy: their addresses, the
# wording for their Dreyfus instruction step, their own generated files
# (packet captures) and their own flags. It also returns the answer key.
#
# Step blocks in lab.md hold the text that changes with the instruction step
# (1 = the exact command is given ... 5 = only the outcome is given, see
# config/difficulty/scales.json):
#
#     :::step 1-2
#     Run `nmap -sT {target_ip}`.
#     :::
#     :::step 3-5
#     Find the web server.
#     :::
#
# Text outside a block is shown at every step. Write {{ and }} for a literal
# { or }. A placeholder with no value is an error: a student must never see a
# literal {target_ip}.
#
# Pure: reads the lab folder in load_lab(), nothing else. No database.

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services.lab_seed import (
    DEFAULT_FLAG_FORMAT,
    EXAMPLE_SECRET,
    SeedKey,
    make_flag,
    rng_for,
)
from app.services.pcap_generators import GENERATORS, GeneratorError

STEPS = (1, 2, 3, 4, 5)

# Where a variable's value comes from.
#   class_list  a column of the class list (a CSV the teacher keeps)
#   inventory   ForgeRange's range inventory (the student's seat, a switch ...)
#   session     the student's running session (the target VM's address ...)
#   generated   made up from the student's seed (a port, a number, a choice)
CONTEXT_SOURCES = ("class_list", "inventory", "session")
SOURCES = CONTEXT_SOURCES + ("generated",)
GENERATED_KINDS = ("port", "int", "choice")

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
_VAR = re.compile(r"\{(\w+)\}")
_STEP_OPEN = re.compile(r"^:::step\s+([1-5])(?:-([1-5]))?\s*$")
_STEP_CLOSE = re.compile(r"^:::\s*$")
_LBRACE = "\x00LB\x00"
_RBRACE = "\x00RB\x00"


class LabError(ValueError):
    """A lab is invalid, or a value it needs is missing."""


@dataclass(frozen=True)
class Lab:
    descriptor: dict
    markdown: str

    @property
    def key(self) -> str:
        return self.descriptor["lab_key"]

    def content_hash(self) -> str:
        """A hash of exactly what was rendered from, kept with each rendering
        so a report can say which version of the lab a student saw."""
        canonical = json.dumps(self.descriptor, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256((canonical + "\n" + self.markdown).encode("utf-8")).hexdigest()


@dataclass
class RenderedLab:
    handout: str
    files: dict[str, bytes] = field(default_factory=dict)
    answer_key: dict[str, Any] = field(default_factory=dict)


def load_lab(folder: str | Path) -> Lab:
    folder = Path(folder)
    with open(folder / "lab.json", encoding="utf-8") as fh:
        descriptor = json.load(fh)
    markdown = (folder / "lab.md").read_text(encoding="utf-8")
    lab = Lab(descriptor=descriptor, markdown=markdown)
    validate_lab(lab)
    return lab


def step_for_level(level: str, scales: dict) -> int:
    """The instruction step a Dreyfus level uses (scales.json: level -> [instruction, environment])."""
    levels = scales.get("levels", {})
    if level not in levels:
        raise LabError(f"unknown Dreyfus level '{level}'")
    return int(levels[level][0])


# ---------------------------------------------------------------- validation

def _check_variable(name: str, spec: Any) -> None:
    if not _NAME.match(name):
        raise LabError(f"variable name '{name}' must be lower case letters, digits and _")
    if name.startswith("flag_"):
        raise LabError(f"variable '{name}': names starting with flag_ are kept for flags")
    if not isinstance(spec, dict):
        raise LabError(f"variable '{name}' must be an object")
    source = spec.get("source")
    if source not in SOURCES:
        raise LabError(f"variable '{name}': source must be one of {list(SOURCES)}")
    if source in CONTEXT_SOURCES:
        extra = set(spec) - {"source", "field", "example", "description"}
        if extra:
            raise LabError(f"variable '{name}': unknown keys {sorted(extra)}")
        if not isinstance(spec.get("example"), str) or not spec["example"]:
            raise LabError(f"variable '{name}' needs an 'example' value for the generic copy")
        if "field" in spec and not _NAME.match(str(spec["field"])):
            raise LabError(f"variable '{name}': bad field name")
        return
    kind = spec.get("kind")
    if kind not in GENERATED_KINDS:
        raise LabError(f"variable '{name}': kind must be one of {list(GENERATED_KINDS)}")
    if kind == "choice":
        options = spec.get("options")
        if not isinstance(options, list) or not options or not all(isinstance(o, str) for o in options):
            raise LabError(f"variable '{name}': a choice needs a list of text 'options'")
        return
    low, high = spec.get("min"), spec.get("max")
    if kind == "port":
        low = 1024 if low is None else low
        high = 65535 if high is None else high
    for value in (low, high):
        if not isinstance(value, int) or isinstance(value, bool):
            raise LabError(f"variable '{name}': min and max must be whole numbers")
    if low > high:
        raise LabError(f"variable '{name}': min is larger than max")
    if kind == "port" and not (1 <= low and high <= 65535):
        raise LabError(f"variable '{name}': a port must be from 1 to 65535")


def _step_blocks(markdown: str) -> list[tuple[int, int, int, int]]:
    """Find the step blocks: (first line, last line, low step, high step)."""
    blocks = []
    open_at = None
    low = high = 0
    for number, line in enumerate(markdown.splitlines()):
        opening = _STEP_OPEN.match(line)
        if opening:
            if open_at is not None:
                raise LabError(f"lab.md line {number + 1}: a step block starts inside another one")
            open_at = number
            low = int(opening.group(1))
            high = int(opening.group(2) or opening.group(1))
            if low > high:
                raise LabError(f"lab.md line {number + 1}: step range runs backwards")
        elif _STEP_CLOSE.match(line):
            if open_at is None:
                raise LabError(f"lab.md line {number + 1}: ':::' with no step block open")
            blocks.append((open_at, number, low, high))
            open_at = None
    if open_at is not None:
        raise LabError(f"lab.md line {open_at + 1}: step block is never closed with ':::'")
    return blocks


def _placeholders(text: str) -> set[str]:
    return set(_VAR.findall(text.replace("{{", "").replace("}}", "")))


def validate_lab(lab: Lab) -> None:
    d = lab.descriptor
    if d.get("object_type") != "lab" or d.get("schema_version") != "1.0":
        raise LabError("lab.json must have object_type 'lab' and schema_version '1.0'")
    for name in ("lab_key", "version", "title"):
        if not isinstance(d.get(name), str) or not d[name]:
            raise LabError(f"lab.json needs a '{name}'")
    if not _NAME.match(d["lab_key"]):
        raise LabError("lab_key must be lower case letters, digits and _")
    allowed = {"schema_version", "object_type", "lab_key", "version", "title", "description",
               "flag_format", "variables", "flags", "files"}
    extra = set(d) - allowed
    if extra:
        raise LabError(f"lab.json: unknown keys {sorted(extra)}")

    flag_format = d.get("flag_format", DEFAULT_FLAG_FORMAT)
    if not isinstance(flag_format, str) or flag_format.count("%s") != 1 or flag_format.count("%") != 1:
        raise LabError("flag_format must contain exactly one %s")

    variables = d.get("variables", {})
    if not isinstance(variables, dict):
        raise LabError("'variables' must be an object")
    for name, spec in variables.items():
        _check_variable(name, spec)

    flags = d.get("flags", {})
    if not isinstance(flags, dict):
        raise LabError("'flags' must be an object")
    for name in flags:
        if not _NAME.match(name):
            raise LabError(f"flag name '{name}' must be lower case letters, digits and _")

    files = d.get("files", {})
    if not isinstance(files, dict):
        raise LabError("'files' must be an object")
    file_values = set(variables) | {f"flag_{n}" for n in flags}
    for file_name, spec in files.items():
        if not _FILE_NAME.match(file_name):
            raise LabError(f"file name '{file_name}' is not allowed")
        if not isinstance(spec, dict) or spec.get("generator") not in GENERATORS:
            raise LabError(f"file '{file_name}': generator must be one of {sorted(GENERATORS)}")
        args = spec.get("args", {})
        if not isinstance(args, dict):
            raise LabError(f"file '{file_name}': 'args' must be an object")
        for arg_value in args.values():
            if isinstance(arg_value, str):
                missing = _placeholders(arg_value) - file_values
                if missing:
                    raise LabError(f"file '{file_name}': no such value {sorted(missing)}")

    _step_blocks(lab.markdown)
    used = _placeholders(lab.markdown)
    leaked = {n for n in used if n.startswith("flag_")}
    if leaked:
        raise LabError(f"lab.md must not show a flag: {sorted(leaked)}")
    missing = used - set(variables)
    if missing:
        raise LabError(f"lab.md uses values lab.json does not declare: {sorted(missing)} "
                       "(write {{ and }} for literal braces)")


# ---------------------------------------------------------------- rendering

def select_step(markdown: str, step: int) -> str:
    """Keep the text outside step blocks, plus the blocks that cover `step`."""
    if step not in STEPS:
        raise LabError(f"instruction step must be 1 to 5, not {step}")
    lines = markdown.splitlines()
    drop = set()
    for first, last, low, high in _step_blocks(markdown):
        drop.add(first)
        drop.add(last)
        if not low <= step <= high:
            drop.update(range(first + 1, last))
    kept = [line for number, line in enumerate(lines) if number not in drop]
    return "\n".join(kept) + ("\n" if markdown.endswith("\n") else "")


def fill(text: str, values: dict[str, str]) -> str:
    """Put the values into the {placeholders}. {{ and }} become { and }."""
    text = text.replace("{{", _LBRACE).replace("}}", _RBRACE)

    def sub(match: re.Match) -> str:
        name = match.group(1)
        if name not in values:
            raise LabError(f"no value for '{{{name}}}'")
        return str(values[name])

    return _VAR.sub(sub, text).replace(_LBRACE, "{").replace(_RBRACE, "}")


def _generated_value(spec: dict, rng) -> str:
    kind = spec["kind"]
    if kind == "choice":
        return rng.choice(spec["options"])
    low = spec.get("min", 1024 if kind == "port" else None)
    high = spec.get("max", 65535 if kind == "port" else None)
    return str(rng.randint(low, high))


def resolve_values(lab: Lab, key: SeedKey, secret: bytes, context: dict[str, dict[str, str]]) -> dict[str, str]:
    """Every variable's value for one student."""
    values = {}
    for name, spec in lab.descriptor.get("variables", {}).items():
        source = spec["source"]
        if source == "generated":
            values[name] = _generated_value(spec, rng_for(secret, key, "var:" + name))
            continue
        field_name = spec.get("field", name)
        value = context.get(source, {}).get(field_name)
        if value is None or str(value).strip() == "":
            raise LabError(f"no value for '{name}': {source} has no '{field_name}' for this student")
        values[name] = str(value).strip()
    return values


def render(lab: Lab, step: int, key: SeedKey, secret: bytes,
           context: dict[str, dict[str, str]] | None = None) -> RenderedLab:
    """One student's copy of a lab, and its answer key."""
    if key.lab_key != lab.key:
        raise LabError(f"seed is for lab '{key.lab_key}', not '{lab.key}'")
    context = context or {}
    values = resolve_values(lab, key, secret, context)
    flag_format = lab.descriptor.get("flag_format", DEFAULT_FLAG_FORMAT)
    flags = {name: make_flag(secret, key, name, flag_format) for name in lab.descriptor.get("flags", {})}

    handout = fill(select_step(lab.markdown, step), values)

    file_values = dict(values)
    file_values.update({f"flag_{name}": flag for name, flag in flags.items()})
    files = {}
    file_answers = {}
    for file_name, spec in lab.descriptor.get("files", {}).items():
        args = {}
        for arg_name, arg_value in spec.get("args", {}).items():
            args[arg_name] = fill(arg_value, file_values) if isinstance(arg_value, str) else arg_value
        try:
            made = GENERATORS[spec["generator"]](rng_for(secret, key, "file:" + file_name), args)
        except GeneratorError as exc:
            raise LabError(f"file '{file_name}': {exc}") from exc
        files[file_name] = made.content
        file_answers[file_name] = dict(made.answers)

    answer_key = {
        "lab_key": lab.key,
        "lab_version": lab.descriptor["version"],
        "content_hash": lab.content_hash(),
        "event": key.event,
        "participant": key.participant,
        "instruction_step": step,
        "values": values,
        "flags": flags,
        "file_answers": file_answers,
        "file_sha256": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    return RenderedLab(handout=handout, files=files, answer_key=answer_key)


def render_example(lab: Lab, step: int) -> RenderedLab:
    """The generic copy: example values, example flags. Safe to print or put
    in git, because its key is public. A teacher with no server uses this."""
    context: dict[str, dict[str, str]] = {source: {} for source in CONTEXT_SOURCES}
    for name, spec in lab.descriptor.get("variables", {}).items():
        if spec["source"] in CONTEXT_SOURCES:
            context[spec["source"]][spec.get("field", name)] = spec["example"]
    key = SeedKey(event="example", participant="example", lab_key=lab.key)
    return render(lab, step, key, EXAMPLE_SECRET, context)
