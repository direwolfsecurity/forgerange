# app/services/learn/packets/builder.py
#
# The packet builder: a student is shown a packet (a SYN, a ping, an ARP
# request ...) and builds the reply, field by field. Pure functions: no
# database, no clock.
#
# A pack's builder.json (learn repo packs/packets/<id>/builder.json):
#
#   {
#     "intro": "Build the reply to each packet.",
#     "hosts":  {"pc": {"os": "windows"}, "web": {"os": "linux", "name": "intranet"}},
#     "values": {"eph": {"number": [49152, 65535]}, "cseq": {"number": [1000, 4000000000]},
#                "sseq": {"number": [1000, 4000000000]}},
#     "puzzles": [
#       {"id": "syn-ack",
#        "title": "Answer the SYN",
#        "ask": "{pc.name} wants a web page from {web.name}. Build the reply.",
#        "hint": "A reply goes back the way the request came.",
#        "explain": "The server swaps the addresses and ports ...",
#        "given": [{"from": "pc", "to": "web", "layers": ["eth", "ip", "tcp"],
#                   "fields": {"tcp.sport": "{eph}", "tcp.dport": "80", "tcp.seq": "{cseq}",
#                              "tcp.ack": "0", "tcp.flags": "SYN"}}],
#        "reply": {"from": "web", "to": "pc", "layers": ["eth", "ip", "tcp"],
#                  "fields": {"tcp.sport": "80", "tcp.dport": "{eph}", "tcp.seq": "{sseq}",
#                             "tcp.ack": "{cseq+1}", "tcp.flags": "SYN, ACK"},
#                  "show": ["eth.type", "ip.proto"],
#                  "any": ["tcp.seq"],
#                  "why": {"tcp.ack": "ACK = the SYN's sequence number + 1."}},
#        "decoys": ["{cseq}", "{cseq+2}", "128"]}
#     ]
#   }
#
# Every try rolls new hosts and values from a secret seed, so the answers
# change every try. "from"/"to" fill in the MACs, IPs and TTL; "fields"
# sets the rest (or overrides). Templates: {value}, {host.ip}, {host.mac},
# {host.name}, {host.ttl}, {host.hops}, {host.ttl_here}, and +N or -N on
# numbers: {cseq+1}.
#
# Fields in the reply are blank for the student to fill, except "show"
# (filled in for them). "any" fields take any valid value (the server picks
# its own starting sequence number). With "build_layers": true the student
# must also pick the layers (ARP has no IP, DNS rides on UDP ...).
#
# Scoring is the PCAP exercise's: 2 tries per puzzle, a hint or a second
# try halves the points, then the puzzle closes and shows the answer.
#
# Standard library only, no imports from the rest of ForgeRange.

from __future__ import annotations

import ipaddress
import random
import re
from dataclasses import dataclass, field

from .fields import (
    FIELDS, LAYERS, NEXT_PROTO, NEXT_TYPE, STACKS, AnswerFormatError, FieldDef, normalize, reference,
)

ENGINE = "packets"
VERSION = 1
TAG = f"{ENGINE}@{VERSION}"

MAX_TRIES = 2
MAX_PUZZLES = 30
MAX_HOSTS = 12
MAX_VALUES = 40
MAX_GIVEN = 4
MAX_DECOYS = 12
MAX_TRAY = 16
SAMPLE_SEEDS = (1, 2, 3, 4, 5, 6, 7, 8)

TOP_KEYS = {"intro", "hosts", "values", "puzzles"}
HOST_KEYS = {"os", "vendor", "name", "internet", "hops"}
PUZZLE_KEYS = {"id", "title", "ask", "hint", "explain", "points", "frameworks", "given", "reply", "decoys"}
PACKET_KEYS = {"label", "from", "to", "layers", "fields"}
REPLY_KEYS = {"from", "to", "layers", "fields", "show", "any", "why", "build_layers"}

OS_TTL = {"windows": 128, "linux": 64, "macos": 64, "cisco": 255}
OUIS = {"Apple": "00:03:93", "Cisco": "00:00:0c", "Dell": "00:14:22", "Google": "00:1a:11",
        "Raspberry Pi": "b8:27:eb", "VMware": "00:50:56", "HP": "3c:d9:2b", "Lenovo": "54:ee:75"}
OS_VENDOR = {"windows": "Dell", "linux": "VMware", "macos": "Apple", "cisco": "Cisco"}
VENDOR_OS = {"Apple": "macos", "Cisco": "cisco", "Raspberry Pi": "linux"}
HOST_PROPS = ("ip", "mac", "name", "os", "vendor", "ttl", "hops", "ttl_here")

NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
HTML_TAG = re.compile(r"<\s*[A-Za-z!/]")
TOKEN = re.compile(r"\{([a-z][a-z0-9_]*(?:\.[a-z_]+)?)([+-][0-9]{1,10})?\}")

# Internet hosts use the documentation ranges (RFC 5737): never a real address.
INTERNET_NETS = (ipaddress.IPv4Network("192.0.2.0/24"), ipaddress.IPv4Network("203.0.113.0/24"))


class BuilderError(ValueError):
    """A pack that can't be built. Message is for authors."""


# ------------------------------------------------------------ checking a pack

def _text(value, name: str, low: int, high: int, errors: list[str], where: str, required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")
    elif HTML_TAG.search(value):
        errors.append(f"{where}: {name} has an HTML tag; use plain text")


def _whole(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _check_hosts(hosts, errors: list[str]) -> None:
    if hosts is None:
        return
    if not isinstance(hosts, dict) or len(hosts) > MAX_HOSTS:
        errors.append(f"hosts must be an object of up to {MAX_HOSTS} hosts")
        return
    for key, spec in hosts.items():
        where = f"hosts.{key}"
        if not NAME.match(key) or key == "gateway":
            errors.append(f"{where}: a host name is lowercase letters, digits and _ (and not 'gateway', "
                          "which is always there)")
        if not isinstance(spec, dict):
            errors.append(f"{where}: must be an object")
            continue
        extra = set(spec) - HOST_KEYS
        if extra:
            errors.append(f"{where}: unknown fields {sorted(extra)}")
        if "os" in spec and spec["os"] not in OS_TTL:
            errors.append(f"{where}: os must be one of {sorted(OS_TTL)}")
        if "vendor" in spec and spec["vendor"] not in OUIS:
            errors.append(f"{where}: vendor must be one of {sorted(OUIS)}")
        if "internet" in spec and not isinstance(spec["internet"], bool):
            errors.append(f"{where}: internet must be true or false")
        if "hops" in spec and (not _whole(spec["hops"], 1, 15) or not spec.get("internet")):
            errors.append(f"{where}: hops is a whole number from 1 to 15, for internet hosts only")
        name = spec.get("name")
        if name is not None:
            names = name if isinstance(name, list) else [name]
            if not names or len(names) > 50 or not all(isinstance(n, str) and 1 <= len(n) <= 60 for n in names):
                errors.append(f"{where}: name is text (1 to 60 characters) or a list of up to 50 names to pick from")


def _check_values(values, errors: list[str]) -> None:
    if values is None:
        return
    if not isinstance(values, dict) or len(values) > MAX_VALUES:
        errors.append(f"values must be an object of up to {MAX_VALUES} values")
        return
    for key, spec in values.items():
        where = f"values.{key}"
        if not NAME.match(key):
            errors.append(f"{where}: a value name is lowercase letters, digits and _")
        if not isinstance(spec, dict) or len(spec) != 1 or next(iter(spec)) not in ("pick", "number"):
            errors.append(f'{where}: must be {{"pick": [...]}} or {{"number": [min, max]}}')
            continue
        arg = next(iter(spec.values()))
        if "pick" in spec:
            if not (isinstance(arg, list) and 1 <= len(arg) <= 100
                    and all(isinstance(a, (str, int)) and not isinstance(a, bool) and len(str(a)) <= 100
                            for a in arg)):
                errors.append(f"{where}: pick is a list of 1 to 100 texts or numbers")
        elif not (isinstance(arg, list) and len(arg) == 2 and _whole(arg[0], 0, 2**32 - 1)
                  and _whole(arg[1], 0, 2**32 - 1) and arg[0] <= arg[1]):
            errors.append(f"{where}: number is [min, max], whole numbers from 0 to 4294967295")


def _check_packet(packet, where: str, reply: bool, errors: list[str]) -> None:
    keys = REPLY_KEYS if reply else PACKET_KEYS
    if not isinstance(packet, dict):
        errors.append(f"{where}: must be an object")
        return
    extra = set(packet) - keys
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")
    layers = packet.get("layers")
    if not isinstance(layers, list) or tuple(layers) not in STACKS:
        errors.append(f"{where}: layers must be one of {[list(s) for s in STACKS]}")
        return
    known = {f.id for key in layers for f in LAYERS[key].fields}
    fields = packet.get("fields") or {}
    if not isinstance(fields, dict):
        errors.append(f"{where}: fields must be an object of field id -> value")
        fields = {}
    for fid, value in fields.items():
        if fid not in known:
            errors.append(f"{where}: {fid} is not a field of {layers}")
        if not isinstance(value, (str, int)) or isinstance(value, bool) or len(str(value)) > 200:
            errors.append(f"{where}: {fid} must be text or a number")
    if not reply:
        _text(packet.get("label"), "label", 1, 80, errors, where, required=False)
        return
    for name in ("show", "any"):
        ids = packet.get(name) or []
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            errors.append(f"{where}: {name} must be a list of field ids")
            continue
        for fid in ids:
            if fid not in known:
                errors.append(f"{where}: {name} names {fid}, which is not a field of {layers}")
    if packet.get("build_layers") is not None and not isinstance(packet["build_layers"], bool):
        errors.append(f"{where}: build_layers must be true or false")
    if packet.get("build_layers") and packet.get("show"):
        errors.append(f"{where}: with build_layers the student picks the layers, so nothing can be shown")
    blanks = known - set(packet.get("show") or [])
    if not blanks:
        errors.append(f"{where}: every field is shown; leave at least one for the student")
    why = packet.get("why") or {}
    if not isinstance(why, dict):
        errors.append(f"{where}: why must be an object of field id -> text")
    else:
        for fid, text in why.items():
            if fid not in known:
                errors.append(f"{where}: why names {fid}, which is not a field of {layers}")
            _text(text, f"why.{fid}", 1, 300, errors, where)


def _template_names(text: str) -> list[str]:
    return [m.group(1) for m in TOKEN.finditer(text)]


def _check_templates(doc: dict, errors: list[str]) -> None:
    """Every {name} is a value, or host.prop of a host (or the gateway)."""
    hosts = set(doc.get("hosts") or {}) | {"gateway"}
    values = set(doc.get("values") or {})

    def look(text, where: str) -> None:
        if not isinstance(text, str):
            return
        stray = TOKEN.sub("", text)
        if "{" in stray or "}" in stray:
            errors.append(f"{where}: a {{ or }} that is not a {{name}}")
        for name in _template_names(text):
            if "." in name:
                host, prop = name.split(".", 1)
                if host not in hosts or prop not in HOST_PROPS:
                    errors.append(f"{where}: {{{name}}} is not a host property "
                                  f"(hosts: {sorted(hosts)}; properties: {list(HOST_PROPS)})")
            elif name not in values:
                errors.append(f"{where}: {{{name}}} is not one of the values {sorted(values)}")

    for puzzle in doc.get("puzzles") or []:
        if not isinstance(puzzle, dict):
            continue
        pid = puzzle.get("id", "?")
        for part in ("title", "ask", "hint", "explain"):
            look(puzzle.get(part), f"puzzle {pid} {part}")
        for decoy in puzzle.get("decoys") or []:
            look(decoy if isinstance(decoy, str) else None, f"puzzle {pid} decoys")
        packets = list(puzzle.get("given") or []) + [puzzle.get("reply")]
        for packet in packets:
            if not isinstance(packet, dict):
                continue
            for fid, value in (packet.get("fields") or {}).items() if isinstance(packet.get("fields"), dict) else []:
                look(value if isinstance(value, str) else None, f"puzzle {pid} {fid}")
            for fid, text in (packet.get("why") or {}).items() if isinstance(packet.get("why"), dict) else []:
                look(text, f"puzzle {pid} why.{fid}")
            for end in ("from", "to"):
                if end in packet and packet[end] not in hosts:
                    errors.append(f"puzzle {pid}: {end} {packet[end]!r} is not a host")


def check_builder(doc, folder: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    """Check builder.json. Returns (settings, puzzles, errors).

    refs_check(value, errors, where) checks a "frameworks" list (shared with
    flash cards, see packs.py). Then 8 sample tries are made: every
    template must work and every value must fit its field, in every try."""
    where = f"{folder}/builder.json"
    if not isinstance(doc, dict):
        return {}, [], [f"{where}: not a JSON object"]
    errors: list[str] = []
    extra = set(doc) - TOP_KEYS
    if extra:
        errors.append(f"unknown fields {sorted(extra)}")
    _text(doc.get("intro"), "intro", 1, 1000, errors, "builder", required=False)
    _check_hosts(doc.get("hosts"), errors)
    _check_values(doc.get("values"), errors)

    puzzles = doc.get("puzzles")
    if not isinstance(puzzles, list) or not 1 <= len(puzzles) <= MAX_PUZZLES:
        errors.append(f"puzzles must be a list of 1 to {MAX_PUZZLES}")
        return {}, [], [f"{where}: {e}" for e in errors]
    seen: set[str] = set()
    for index, puzzle in enumerate(puzzles):
        spot = f"puzzle {index + 1}"
        if not isinstance(puzzle, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(puzzle) - PUZZLE_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        pid = puzzle.get("id")
        if not isinstance(pid, str) or not SLUG.match(pid) or len(pid) > 64:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
        elif pid in seen:
            errors.append(f"{spot}: id {pid!r} is used twice")
        else:
            seen.add(pid)
            spot = f"puzzle {pid}"
        _text(puzzle.get("title"), "title", 3, 80, errors, spot)
        _text(puzzle.get("ask"), "ask", 5, 500, errors, spot)
        _text(puzzle.get("hint"), "hint", 1, 400, errors, spot, required=False)
        _text(puzzle.get("explain"), "explain", 1, 1000, errors, spot)
        points = puzzle.get("points", 1)
        if not _whole(points, 1, 5):
            errors.append(f"{spot}: points must be a whole number from 1 to 5")
        refs_check(puzzle.get("frameworks"), errors, spot)
        given = puzzle.get("given")
        if not isinstance(given, list) or not 1 <= len(given) <= MAX_GIVEN:
            errors.append(f"{spot}: given must be a list of 1 to {MAX_GIVEN} packets")
        else:
            for n, packet in enumerate(given):
                _check_packet(packet, f"{spot} given {n + 1}", False, errors)
        _check_packet(puzzle.get("reply"), f"{spot} reply", True, errors)
        decoys = puzzle.get("decoys") or []
        if not isinstance(decoys, list) or len(decoys) > MAX_DECOYS or not all(
                isinstance(d, (str, int)) and not isinstance(d, bool) and len(str(d)) <= 60 for d in decoys):
            errors.append(f"{spot}: decoys must be a list of up to {MAX_DECOYS} short texts or numbers")
    _check_templates(doc, errors)

    if not errors:
        settings = {k: doc[k] for k in ("intro", "hosts", "values") if k in doc}
        clean = [dict(p) for p in puzzles]
        for seed in SAMPLE_SEEDS:
            try:
                make_try(settings, clean, seed)
            except BuilderError as error:
                errors.append(f"sample try {seed}: {error}")
                break
    if errors:
        return {}, [], [f"{where}: {e}" for e in errors]
    return settings, clean, []


# ------------------------------------------------------------ one try

@dataclass
class Host:
    key: str
    ip: str
    mac: str          # as seen on the local network (an internet host's is the gateway's)
    name: str
    os: str
    vendor: str
    hops: int = 0

    @property
    def ttl(self) -> int:
        return OS_TTL[self.os]

    @property
    def ttl_here(self) -> int:
        """The TTL its packets have when they reach the local network."""
        return self.ttl - self.hops


@dataclass
class Packet:
    label: str
    layers: tuple[str, ...]
    values: dict[str, str]          # field id -> standard form


@dataclass
class PuzzleTry:
    id: str
    title: str
    ask: str
    hint: str | None
    explain: str
    points: int
    given: list[Packet]
    answer: Packet
    show: list[str]
    any: list[str]
    why: dict[str, str]
    tray: list[str]
    build_layers: bool


@dataclass
class TryMade:
    hosts: dict[str, Host]
    env: dict[str, str]
    puzzles: dict[str, PuzzleTry] = field(default_factory=dict)


def _mac(rng: random.Random, vendor: str) -> str:
    tail = ":".join(f"{rng.randrange(256):02x}" for _ in range(3))
    return f"{OUIS[vendor]}:{tail}"


def _roll_hosts(spec: dict, rng: random.Random) -> dict[str, Host]:
    family = rng.randrange(3)
    if family == 0:
        net = ipaddress.IPv4Network(f"192.168.{rng.randrange(0, 255)}.0/24")
    elif family == 1:
        net = ipaddress.IPv4Network(f"10.{rng.randrange(0, 256)}.{rng.randrange(0, 256)}.0/24")
    else:
        net = ipaddress.IPv4Network(f"172.{rng.randrange(16, 32)}.{rng.randrange(0, 256)}.0/24")
    gateway = Host("gateway", str(net.network_address + 1), _mac(rng, "Cisco"), "gateway", "cisco", "Cisco")
    hosts = {"gateway": gateway}
    used = {gateway.ip}
    for key, host in (spec or {}).items():
        vendor = host.get("vendor") or OS_VENDOR[host.get("os", "linux")]
        os_name = host.get("os") or VENDOR_OS.get(vendor, "linux")
        names = host.get("name") or key
        name = rng.choice(names) if isinstance(names, list) else names
        if host.get("internet"):
            pool = rng.choice(INTERNET_NETS)
            ip = str(pool.network_address + rng.randrange(1, 255))
            while ip in used:
                ip = str(pool.network_address + rng.randrange(1, 255))
            hops = host.get("hops") or rng.randint(5, 11)
            made = Host(key, ip, gateway.mac, name, os_name, vendor, hops)
        else:
            ip = str(net.network_address + rng.randrange(2, 255))
            while ip in used:
                ip = str(net.network_address + rng.randrange(2, 255))
            made = Host(key, ip, _mac(rng, vendor), name, os_name, vendor)
        used.add(ip)
        hosts[key] = made
    return hosts


def _roll_env(settings: dict, rng: random.Random) -> tuple[dict[str, Host], dict[str, str]]:
    hosts = _roll_hosts(settings.get("hosts") or {}, rng)
    env: dict[str, str] = {}
    for key, host in hosts.items():
        for prop in HOST_PROPS:
            env[f"{key}.{prop}"] = str(getattr(host, prop))
    for key, spec in (settings.get("values") or {}).items():
        if "pick" in spec:
            env[key] = str(rng.choice(spec["pick"]))
        else:
            low, high = spec["number"]
            env[key] = str(rng.randint(low, high))
    return hosts, env


def render(text: str, env: dict[str, str]) -> str:
    """Fill in {name} and {name+N}. A +N on something that isn't a number is
    an author error. TCP numbers wrap at 2^32 when the field is checked."""
    def one(match: re.Match) -> str:
        name, offset = match.group(1), match.group(2)
        if name not in env:
            raise BuilderError(f"{{{name}}} has no value")
        value = env[name]
        if not offset:
            return value
        if not value.isdigit():
            raise BuilderError(f"{{{name}{offset}}}: {name} is {value!r}, not a number")
        return str(int(value) + int(offset))
    return TOKEN.sub(one, text)


def _fit(fdef: FieldDef, text: str, where: str) -> str:
    if fdef.id in ("tcp.seq", "tcp.ack") and text.isdigit():
        text = str(int(text) % 2**32)
    try:
        return normalize(fdef, text)
    except AnswerFormatError as error:
        raise BuilderError(f"{where}: {text!r} does not fit {fdef.id} ({error})") from error


def _packet(spec: dict, hosts: dict[str, Host], env: dict[str, str], where: str) -> Packet:
    layers = tuple(spec["layers"])
    src = hosts.get(spec.get("from", ""))
    dst = hosts.get(spec.get("to", ""))
    raw: dict[str, str] = {}
    if src is not None:
        raw.update({"eth.src": src.mac, "ip.src": src.ip, "ip.ttl": str(src.ttl_here),
                    "arp.sender_mac": src.mac, "arp.sender_ip": src.ip})
    if dst is not None:
        raw.update({"eth.dst": dst.mac, "ip.dst": dst.ip, "arp.target_ip": dst.ip})
    for low, high in zip(layers, layers[1:]):
        if low == "eth":
            raw["eth.type"] = NEXT_TYPE[high]
        if low == "ip":
            raw["ip.proto"] = NEXT_PROTO[high]
    for fid, value in (spec.get("fields") or {}).items():
        raw[fid] = render(str(value), env)
    values: dict[str, str] = {}
    for key in layers:
        for fdef in LAYERS[key].fields:
            if fdef.id in raw:
                values[fdef.id] = _fit(fdef, raw[fdef.id], where)
            elif fdef.kind == "flags":
                values[fdef.id] = "none"
            elif not fdef.optional:
                raise BuilderError(f"{where}: {fdef.id} has no value (set it in fields, or give from/to)")
    return Packet(spec.get("label") or "", layers, values)


def _puzzle(spec: dict, hosts: dict[str, Host], env: dict[str, str], rng: random.Random) -> PuzzleTry:
    pid = spec["id"]
    given = [_packet(p, hosts, env, f"puzzle {pid} given {n + 1}") for n, p in enumerate(spec["given"])]
    reply_spec = spec["reply"]
    answer = _packet(reply_spec, hosts, env, f"puzzle {pid} reply")
    show = [fid for fid in reply_spec.get("show") or [] if fid in answer.values]
    anyv = [fid for fid in reply_spec.get("any") or [] if fid in answer.values]
    seen = {v for p in given for v in p.values.values()}
    tray: list[str] = []
    for fid, value in answer.values.items():
        kind = FIELDS[fid].kind
        if fid in show or fid in anyv or kind in ("flags", "choice") or value in seen:
            continue
        if value not in tray:
            tray.append(value)
    for decoy in spec.get("decoys") or []:
        value = render(str(decoy), env)
        if value not in tray:
            tray.append(value)
    rng.shuffle(tray)
    if len(tray) > MAX_TRAY:
        raise BuilderError(f"puzzle {pid}: the tray would hold {len(tray)} values; the most is {MAX_TRAY}. "
                           "Use fewer decoys.")
    hint = spec.get("hint")
    return PuzzleTry(
        id=pid, title=render(spec["title"], env), ask=render(spec["ask"], env),
        hint=render(hint, env) if hint else None, explain=render(spec["explain"], env),
        points=spec.get("points", 1), given=given, answer=answer, show=show, any=anyv,
        why={fid: render(text, env) for fid, text in (reply_spec.get("why") or {}).items()},
        tray=tray, build_layers=bool(reply_spec.get("build_layers")),
    )


def make_try(settings: dict, puzzles: list[dict], seed: int) -> TryMade:
    """Everything one try needs, made again from its seed (milliseconds)."""
    rng = random.Random(seed)
    hosts, env = _roll_env(settings, rng)
    made = TryMade(hosts=hosts, env=env)
    for spec in puzzles:
        made.puzzles[spec["id"]] = _puzzle(spec, hosts, env, random.Random(f"{seed}:{spec['id']}"))
    return made


# ------------------------------------------------------------ playing

def new_state() -> dict:
    return {"state": "open", "tries": 0, "hint": False, "points": 0, "last": None}


def take_hint(state: dict) -> dict:
    if state["state"] == "open":
        state = {**state, "hint": True}
    return state


def _read_layers(puzzle: PuzzleTry, layers) -> tuple[str, ...]:
    if not puzzle.build_layers:
        return puzzle.answer.layers
    if not isinstance(layers, list) or not 1 <= len(layers) <= 4 or not all(k in LAYERS for k in layers):
        raise AnswerFormatError("Pick the layers first, bottom layer first.")
    if len(set(layers)) != len(layers):
        raise AnswerFormatError("Each layer can be used once.")
    return tuple(layers)


def grade(puzzle: PuzzleTry, layers, values) -> dict:
    """Check one build. Returns {layers, values, marks, stack_ok, right}.
    Raises AnswerFormatError (no try used) for a box left empty or a value
    of the wrong shape."""
    chosen = _read_layers(puzzle, layers)
    values = values if isinstance(values, dict) else {}
    clean: dict[str, str] = {}
    for key in chosen:
        for fdef in LAYERS[key].fields:
            if fdef.id in puzzle.show:
                clean[fdef.id] = puzzle.answer.values[fdef.id]
                continue
            text = values.get(fdef.id)
            if fdef.optional and (text is None or str(text).strip() == ""):
                continue
            clean[fdef.id] = normalize(fdef, text)
    marks: dict[str, bool] = {}
    for fid, value in clean.items():
        if fid in puzzle.show:
            continue
        if fid not in puzzle.answer.values:
            marks[fid] = False             # a field of a layer that doesn't belong, or an extra answer
        elif fid in puzzle.any:
            marks[fid] = True
        else:
            marks[fid] = value == puzzle.answer.values[fid]
    for fid in puzzle.answer.values:       # an optional field the answer has but the build left out
        if fid not in clean and fid.split(".")[0] in chosen and fid not in puzzle.show:
            marks[fid] = False
    stack_ok = chosen == puzzle.answer.layers
    right = stack_ok and all(marks.values())
    return {"layers": list(chosen), "values": clean, "marks": marks, "stack_ok": stack_ok, "right": right}


def submit(state: dict, puzzle: PuzzleTry, layers, values) -> tuple[dict, dict]:
    """One try at a puzzle. Returns (new state, the graded build)."""
    if state["state"] != "open":
        raise ValueError("this puzzle is closed")
    result = grade(puzzle, layers, values)
    state = {**state, "tries": state["tries"] + 1,
             "last": {k: result[k] for k in ("layers", "values", "marks", "stack_ok")}}
    if result["right"]:
        full = state["tries"] == 1 and not state["hint"]
        state["state"] = "right"
        state["points"] = puzzle.points if full else puzzle.points / 2
    elif state["tries"] >= MAX_TRIES:
        state["state"] = "wrong"
        state["points"] = 0
    return state, result


def summary(states: dict[str, dict], puzzles: list[dict]) -> dict:
    """total = puzzles, seen = closed, known = right, score = % of points."""
    total_points = sum(p.get("points", 1) for p in puzzles)
    earned = sum(states.get(p["id"], {}).get("points", 0) for p in puzzles)
    closed = [p for p in puzzles if states.get(p["id"], {}).get("state", "open") != "open"]
    right = [p for p in puzzles if states.get(p["id"], {}).get("state") == "right"]
    return {
        "total": len(puzzles),
        "seen": len(closed),
        "known": len(right),
        "score": round(100 * earned / total_points) if total_points else 0,
        "done": bool(puzzles) and len(closed) == len(puzzles),
    }


def _shown_packet(packet: Packet) -> dict:
    return {
        "label": packet.label,
        "layers": [
            {"key": key, "name": LAYERS[key].name,
             "fields": [{"id": f.id, "label": f.label, "value": packet.values[f.id], "wireshark": f.wireshark}
                        for f in LAYERS[key].fields if f.id in packet.values]}
            for key in packet.layers
        ],
    }


def view(puzzle: PuzzleTry, state: dict | None) -> dict:
    """What the student sees of one puzzle. Answers only once it is closed."""
    state = state or new_state()
    closed = state["state"] != "open"
    reply_layers = None if puzzle.build_layers and not closed else list(puzzle.answer.layers)
    out = {
        "id": puzzle.id,
        "title": puzzle.title,
        "ask": puzzle.ask,
        "points": puzzle.points,
        "state": state["state"],
        "tries_left": 0 if closed else max(0, MAX_TRIES - state["tries"]),
        "has_hint": bool(puzzle.hint),
        "hint": puzzle.hint if puzzle.hint and (state["hint"] or closed) else None,
        "earned": state["points"],
        "build_layers": puzzle.build_layers,
        "given": [_shown_packet(p) for p in puzzle.given],
        "reply_layers": reply_layers,
        "shown": {fid: puzzle.answer.values[fid] for fid in puzzle.show},
        "tray": list(puzzle.tray),
        "last": state.get("last"),
        "reveal": None,
    }
    if closed:
        out["reveal"] = {
            "packet": _shown_packet(puzzle.answer),
            "any": list(puzzle.any),
            "why": dict(puzzle.why),
            "explain": puzzle.explain,
        }
    return out


def catalog() -> dict:
    """Layers and fields, for the student page (same as the authors' reference)."""
    return reference()


# ------------------------------------------------------------ for authors

def _packet_text(packet: Packet, marks: dict[str, str] | None = None) -> list[str]:
    lines: list[str] = []
    for key in packet.layers:
        parts = []
        for fdef in LAYERS[key].fields:
            if fdef.id in packet.values:
                tag = (marks or {}).get(fdef.id, "")
                parts.append(f"{fdef.label}={packet.values[fdef.id]}{tag}")
        lines.append(f"    {LAYERS[key].name}: " + ", ".join(parts))
    return lines


def text_view(made: TryMade) -> str:
    """One try as plain text, answers included: what an author reads to
    check every puzzle makes sense. [shown] = filled in for the student,
    [any] = any value is right."""
    out: list[str] = ["Hosts: " + ", ".join(f"{h.key} {h.ip} {h.mac} ({h.os}, {h.name})"
                                             for h in made.hosts.values())]
    for puzzle in made.puzzles.values():
        out.append("")
        out.append(f"== {puzzle.id}: {puzzle.title} ({puzzle.points} point{'s' if puzzle.points != 1 else ''})")
        out.append(f"  Ask: {puzzle.ask}")
        if puzzle.hint:
            out.append(f"  Hint: {puzzle.hint}")
        for n, packet in enumerate(puzzle.given, 1):
            out.append(f"  Given {n}{': ' + packet.label if packet.label else ''}")
            out += _packet_text(packet)
        marks = {fid: " [shown]" for fid in puzzle.show}
        marks.update({fid: " [any]" for fid in puzzle.any})
        out.append("  Answer" + (" (the student picks the layers too)" if puzzle.build_layers else ""))
        out += _packet_text(puzzle.answer, marks)
        out.append("  Tray: " + (", ".join(puzzle.tray) or "(empty)"))
        for fid, text in puzzle.why.items():
            out.append(f"  Why {fid}: {text}")
        out.append(f"  Explain: {puzzle.explain}")
    return "\n".join(out)
