# app/services/learn/pcap/recipe.py
#
# Recipes: new kinds of traffic written as DATA in a pack, not as code.
#
# A built-in scenario (arp.py) is Python that a ForgeRange developer writes.
# A recipe is the "traffic" block of a pack's exercise.json. A teacher (or a
# teacher's AI) lists the hosts, some random values and the steps (an ARP
# lookup, a DNS lookup, a TCP connection, an HTTP request ...), then names
# the facts that questions ask about. Nothing in a recipe is ever run as
# code: it only picks from the blocks below, inside fixed limits.
#
#   "traffic": {
#     "hosts":  {"pc": {"os": "windows"}, "web": {"vendor": "Dell", "name": "intranet.northwind.example"}},
#     "values": {"user": {"words": "usernames"}, "pass": {"words": "passwords"}},
#     "steps": [
#       {"do": "dns",  "name": "lookup", "from": "pc", "query": "{web.name}", "answer": "{web.ip}"},
#       {"do": "http", "name": "login",  "from": "pc", "to": "web", "method": "POST", "path": "/login",
#        "headers": {"Content-Type": "application/x-www-form-urlencoded"},
#        "body": "user={user}&pass={pass}", "status": 302}
#     ],
#     "facts": {
#       "password":  {"kind": "text", "value": "{pass}", "frame": "login.request",
#                     "field": "urlencoded-form.value"},
#       "web_ip":    {"kind": "ip", "frame": "lookup.response", "field": "dns.a"},
#       "login_frame": {"frame_number": "login.request"}
#     }
#   }
#
# Every try runs the recipe again with a new random seed: new network, new
# addresses, new values. Facts are worked out from the frames that were
# made, and a fact that says it is in a field must really be there, or the
# pack does not load.
#
# The full format, with every block and its frame labels, is in the learn
# repo's PCAP-AUTHORING.md.
#
# Standard library only.

from __future__ import annotations

import base64
import ipaddress
import random
import re
import struct
from dataclasses import dataclass, field

from . import layers as L
from . import protocols as P
from .arp import REPLY, REQUEST, VENDORS, ZERO_MAC, arp_frame
from .scenarios import Fact, FactSpec, FACT_KINDS, Scenario, ScenarioError
from .trace import BROADCAST_MAC, Field, Frame, Trace
from .words import WORDS

RECIPE_VERSION = 1

# Limits: a recipe can't make the server do much work.
MAX_HOSTS = 40
MAX_VALUES = 60
MAX_STEPS = 80
MAX_REPEAT = 30
MAX_FACTS = 80
MAX_FRAMES = 3000
MAX_TEXT = 2000          # characters in one template
MAX_PAYLOAD = 1400       # bytes in one message (one TCP segment, no splitting)
MAX_MESSAGES = 40

OUIS = {**VENDORS, "Cisco": "00:00:0c"}
OS_TTL = {"windows": 128, "linux": 64, "macos": 64, "cisco": 255}
VENDOR_OS = {"Apple": "macos", "Cisco": "cisco", "Raspberry Pi": "linux"}

NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
STEP_NAME = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
FIELD_NAME = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z0-9_]+)+$")
TOKEN = re.compile(r"\{\{|\}\}|\{([a-z][a-z0-9_]*(?:\.[a-z]+)?)\}")
HOST_PROPS = ("ip", "mac", "vendor", "name", "os", "ttl", "hops")

TOP_KEYS = {"network", "hosts", "values", "steps", "facts"}
HOST_KEYS = {"vendor", "os", "ip", "mac", "name", "internet", "hops"}
VALUE_KINDS = ("pick", "words", "number", "text", "base64", "hex")
FACT_KEYS = {"kind", "about", "value", "frame", "field", "filter", "choices", "frame_number", "count"}
COMMON_STEP_KEYS = {"do", "name", "repeat", "gap_ms"}
STEP_KEYS: dict[str, tuple[set[str], set[str]]] = {
    # block: (required keys, optional keys)
    "arp": ({"from", "to"}, {"answered"}),
    "ping": ({"from", "to"}, {"count", "answered"}),
    "traceroute": ({"from", "to"}, {"probes"}),
    "udp": ({"from", "to", "port", "messages"}, {"sport", "protocol"}),
    "tcp": ({"from", "to", "port"}, {"sport", "messages", "protocol", "open", "close"}),
    "http": ({"from", "to"}, {"port", "sport", "method", "path", "host", "headers", "body", "marks", "status",
                              "reason", "response_headers", "response_body", "response_marks", "close"}),
    "dns": ({"from", "query"}, {"server", "answer", "ttl", "nxdomain"}),
    "dhcp": ({"client"}, {"server", "lease"}),
    "tls": ({"from", "to"}, {"port", "sport", "sni", "records", "close"}),
    "noise": ({"count"}, {"kinds"}),
}
MESSAGE_KEYS = {"from", "data", "hex", "name", "marks", "info"}
NOISE_KINDS = ("arp", "dns", "ping")


class RecipeError(ScenarioError):
    """A recipe that can't be run. The message says where and why, for people."""


# ------------------------------------------------------------ checking the shape

def check_recipe(doc: object) -> list[str]:
    """Shape checks that need no run: keys, names, types, limits.
    (Running sample tries then finds the rest: see exercise.py.)"""
    if not isinstance(doc, dict):
        return ["traffic must be an object"]
    errors: list[str] = []
    extra = set(doc) - TOP_KEYS
    if extra:
        errors.append(f"traffic: unknown fields {sorted(extra)}")
    network = doc.get("network")
    if network is not None:
        try:
            net = ipaddress.IPv4Network(network)
            if not net.is_private or not 16 <= net.prefixlen <= 28:
                raise ValueError
        except (ValueError, TypeError):
            errors.append("traffic.network must be a private network from /16 to /28, like 192.168.50.0/24")

    hosts = doc.get("hosts") or {}
    if not isinstance(hosts, dict) or len(hosts) > MAX_HOSTS:
        errors.append(f"traffic.hosts must be an object with at most {MAX_HOSTS} hosts")
        hosts = {}
    for name, spec in hosts.items():
        where = f"traffic.hosts.{name}"
        if not NAME.match(name):
            errors.append(f"{where}: host names are lowercase letters, digits and _")
        if not isinstance(spec, dict):
            errors.append(f"{where}: must be an object")
            continue
        extra = set(spec) - HOST_KEYS
        if extra:
            errors.append(f"{where}: unknown fields {sorted(extra)}")
        if name == "gateway" and set(spec) - {"name", "ip"}:
            errors.append(f"{where}: the gateway can only set name and ip")
        if "vendor" in spec and spec["vendor"] not in OUIS:
            errors.append(f"{where}: vendor must be one of {sorted(OUIS)}")
        if "os" in spec and spec["os"] not in OS_TTL:
            errors.append(f"{where}: os must be one of {sorted(OS_TTL)}")
        if "internet" in spec and not isinstance(spec["internet"], bool):
            errors.append(f"{where}: internet must be true or false")
        if "hops" in spec and not _whole(spec["hops"], 1, 15):
            errors.append(f"{where}: hops must be a whole number from 1 to 15")
        if "hops" in spec and not spec.get("internet"):
            errors.append(f"{where}: only internet hosts have hops")
        for key in ("ip", "mac", "name"):
            if key in spec and not isinstance(spec[key], str):
                errors.append(f"{where}: {key} must be text")

    values = doc.get("values") or {}
    if not isinstance(values, dict) or len(values) > MAX_VALUES:
        errors.append(f"traffic.values must be an object with at most {MAX_VALUES} values")
        values = {}
    for name, spec in values.items():
        where = f"traffic.values.{name}"
        if not NAME.match(name) or name in hosts or name == "n":
            errors.append(f"{where}: value names are lowercase letters, digits and _, not a host name, not n")
        if not isinstance(spec, dict) or len(spec) != 1 or next(iter(spec)) not in VALUE_KINDS:
            errors.append(f"{where}: must be one of {{\"pick\": [...]}}, {{\"words\": list}}, "
                          "{\"number\": [low, high]}, {\"text\": ...}, {\"base64\": ...}, {\"hex\": bytes}")
            continue
        kind, arg = next(iter(spec.items()))
        if kind == "pick" and not (isinstance(arg, list) and 1 <= len(arg) <= 100
                                   and all(isinstance(a, str) and len(a) <= 200 for a in arg)):
            errors.append(f"{where}: pick needs a list of 1 to 100 short texts")
        if kind == "words" and arg not in WORDS:
            errors.append(f"{where}: words must be one of {sorted(WORDS)}")
        if kind == "number" and not (isinstance(arg, list) and len(arg) == 2 and _whole(arg[0], 0, 10**9)
                                     and _whole(arg[1], 0, 10**9) and arg[0] <= arg[1]):
            errors.append(f"{where}: number needs [low, high], whole numbers, low <= high")
        if kind in ("text", "base64") and not (isinstance(arg, str) and len(arg) <= MAX_TEXT):
            errors.append(f"{where}: {kind} needs a text template")
        if kind == "hex" and not _whole(arg, 1, 64):
            errors.append(f"{where}: hex needs a number of bytes from 1 to 64")

    steps = doc.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        errors.append(f"traffic.steps must be a list of 1 to {MAX_STEPS} steps")
        steps = []
    names: set[str] = set()
    for index, step in enumerate(steps):
        where = f"traffic.steps[{index + 1}]"
        if not isinstance(step, dict) or step.get("do") not in STEP_KEYS:
            errors.append(f"{where}: do must be one of {sorted(STEP_KEYS)}")
            continue
        required, optional = STEP_KEYS[step["do"]]
        missing = required - set(step)
        if missing:
            errors.append(f"{where} ({step['do']}): missing {sorted(missing)}")
        extra = set(step) - required - optional - COMMON_STEP_KEYS
        if extra:
            errors.append(f"{where} ({step['do']}): unknown fields {sorted(extra)}")
        name = step.get("name")
        if name is not None:
            if not isinstance(name, str) or not STEP_NAME.match(name):
                errors.append(f"{where}: name is lowercase letters, digits, - and _")
            elif name in names:
                errors.append(f"{where}: step name {name!r} is used twice")
            names.add(name)
        if "repeat" in step and not _count_ok(step["repeat"], 1, MAX_REPEAT):
            errors.append(f"{where}: repeat must be 1 to {MAX_REPEAT}, or [low, high]")
        if "gap_ms" in step and not _count_ok(step["gap_ms"], 0, 600_000):
            errors.append(f"{where}: gap_ms must be 0 to 600000, or [low, high]")
        for key in ("marks", "response_marks"):
            if key in step:
                errors += _marks_errors(step[key], f"{where}.{key}")
        for key in ("headers", "response_headers"):
            if key in step and not (isinstance(step[key], dict)
                                    and all(isinstance(k, str) and isinstance(v, str) for k, v in step[key].items())):
                errors.append(f"{where}.{key}: must be an object of header name -> text")
        if "messages" in step:
            messages = step["messages"]
            if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES:
                errors.append(f"{where}.messages: a list of 1 to {MAX_MESSAGES} messages")
                continue
            for number, message in enumerate(messages, start=1):
                spot = f"{where}.messages[{number}]"
                if not isinstance(message, dict):
                    errors.append(f"{spot}: must be an object")
                    continue
                extra = set(message) - MESSAGE_KEYS
                if extra:
                    errors.append(f"{spot}: unknown fields {sorted(extra)}")
                if message.get("from") not in ("client", "server"):
                    errors.append(f"{spot}: from must be \"client\" or \"server\"")
                if ("data" in message) == ("hex" in message):
                    errors.append(f"{spot}: give data (text) or hex, one of them")
                if "name" in message and not (isinstance(message["name"], str) and STEP_NAME.match(message["name"])):
                    errors.append(f"{spot}: name is lowercase letters, digits, - and _")
                if "marks" in message:
                    errors += _marks_errors(message["marks"], f"{spot}.marks")
        if step["do"] == "tcp":
            if step.get("open", "handshake") not in ("handshake", "refused", "filtered"):
                errors.append(f"{where}: open must be handshake, refused or filtered")
        if step["do"] in ("tcp", "http", "tls"):
            if step.get("close", "fin") not in ("fin", "server-fin", "rst", "none"):
                errors.append(f"{where}: close must be fin, server-fin, rst or none")
        if step["do"] == "noise":
            kinds = step.get("kinds", list(NOISE_KINDS))
            if not isinstance(kinds, list) or not kinds or set(kinds) - set(NOISE_KINDS):
                errors.append(f"{where}: kinds is a list from {list(NOISE_KINDS)}")
            if not _count_ok(step["count"], 1, 200):
                errors.append(f"{where}: noise count must be 1 to 200, or [low, high]")

    facts = doc.get("facts")
    if not isinstance(facts, dict) or not 1 <= len(facts) <= MAX_FACTS:
        errors.append(f"traffic.facts must be an object with 1 to {MAX_FACTS} facts")
        facts = {}
    for name, spec in facts.items():
        where = f"traffic.facts.{name}"
        if not NAME.match(name):
            errors.append(f"{where}: fact names are lowercase letters, digits and _")
        if not isinstance(spec, dict):
            errors.append(f"{where}: must be an object")
            continue
        extra = set(spec) - FACT_KEYS
        if extra:
            errors.append(f"{where}: unknown fields {sorted(extra)}")
        ways = [k for k in ("frame", "frame_number", "count") if k in spec]
        if len(ways) > 1:
            errors.append(f"{where}: use only one of frame, frame_number, count")
        if not ways and "value" not in spec:
            errors.append(f"{where}: needs a value, a frame + field, a frame_number or a count")
        if "frame" in spec and "field" not in spec:
            errors.append(f"{where}: frame needs a field (the Wireshark field name)")
        if "field" in spec and not (isinstance(spec["field"], str) and FIELD_NAME.match(spec["field"])):
            errors.append(f"{where}: field must be a Wireshark field name, like tcp.dstport")
        kind = spec.get("kind", "number" if ways and ways[0] in ("frame_number", "count") else "text")
        if kind not in FACT_KINDS:
            errors.append(f"{where}: kind must be one of {list(FACT_KINDS)}")
        if ("frame_number" in spec or "count" in spec) and kind != "number":
            errors.append(f"{where}: frame_number and count facts are numbers")
        if "choices" in spec and not (kind == "text" and isinstance(spec["choices"], list)
                                      and 2 <= len(spec["choices"]) <= 12
                                      and all(isinstance(c, str) and c for c in spec["choices"])):
            errors.append(f"{where}: choices is a list of 2 to 12 texts, for text facts only")
        if "count" in spec:
            count = spec["count"]
            if not isinstance(count, dict) or set(count) - {"step", "label", "protocol"}:
                errors.append(f"{where}: count is an object with step, label and/or protocol ({{}} = all frames)")
        if "about" in spec and not (isinstance(spec["about"], str) and len(spec["about"]) <= 300):
            errors.append(f"{where}: about is a short text")
    return errors


def _whole(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _count_ok(value, low: int, high: int) -> bool:
    if isinstance(value, list):
        return len(value) == 2 and _whole(value[0], low, high) and _whole(value[1], low, high) and value[0] <= value[1]
    return _whole(value, low, high)


def _marks_errors(marks, where: str) -> list[str]:
    if not isinstance(marks, dict) or len(marks) > 20:
        return [f"{where}: must be an object of Wireshark field name -> text in the message"]
    return [f"{where}: {name!r} is not a Wireshark field name, like ftp.request.arg"
            for name in marks if not FIELD_NAME.match(name)]


# ------------------------------------------------------------ hosts

@dataclass
class Host:
    key: str
    ip: str
    mac: str
    vendor: str
    os: str
    internet: bool = False
    hops: int = 0                  # internet hosts: routers between here and there (gateway included)
    name: str = ""
    routers: list[str] = field(default_factory=list)
    ident: int = 0                 # the next IP ID this host sends

    @property
    def ttl(self) -> int:
        return OS_TTL[self.os]

    def next_ident(self) -> int:
        self.ident = (self.ident + 1) & 0xFFFF
        return self.ident


def _random_network(rng: random.Random) -> ipaddress.IPv4Network:
    family = rng.randrange(3)
    if family == 0:
        return ipaddress.IPv4Network(f"192.168.{rng.randrange(0, 255)}.0/24")
    if family == 1:
        return ipaddress.IPv4Network(f"10.{rng.randrange(0, 256)}.{rng.randrange(0, 256)}.0/24")
    return ipaddress.IPv4Network(f"172.{rng.randrange(16, 32)}.{rng.randrange(0, 256)}.0/24")


# Internet hosts use the documentation ranges (RFC 5737), routers use the
# benchmark range (RFC 2544), so no capture ever names a real address.
INTERNET_NETS = (ipaddress.IPv4Network("192.0.2.0/24"), ipaddress.IPv4Network("203.0.113.0/24"))
ROUTER_NET = ipaddress.IPv4Network("198.18.0.0/15")


# ------------------------------------------------------------ running a recipe

@dataclass
class _Ctx:
    step: dict
    where: str
    prefix: str             # frame labels start with this: "login." or "login#2."
    env: dict[str, str]


class Run:
    def __init__(self, doc: dict, rng: random.Random):
        self.doc = doc
        self.rng = rng
        self.trace = Trace()
        self.frames_made = 0
        self.labels: dict[str, Frame] = {}
        self.steps_of: dict[str, str] = {}      # frame label -> step name
        self.env: dict[str, str] = {}
        self.hosts: dict[str, Host] = {}
        self.used_ips: set[str] = set()
        self.used_macs: set[str] = set()
        self.clock = rng.randrange(100_000, 900_000)
        self.noise: list[tuple[int, list[str]]] = []
        self.noise_hosts: list[Host] = []
        self.queried: set[str] = set()

    # ---------- setting up

    def build(self) -> tuple[list[Frame], dict[str, Fact]]:
        network = self.doc.get("network")
        self.net = ipaddress.IPv4Network(network) if network else _random_network(self.rng)
        self._make_hosts()
        for host in self.hosts.values():
            for prop in HOST_PROPS:
                if prop != "name":   # names can use values, so they come after them
                    self.env[f"{host.key}.{prop}"] = str(getattr(host, prop))
        self._make_values()
        for key, spec in (self.doc.get("hosts") or {}).items():
            if "name" in spec:
                name = self.render(spec["name"], self.env, f"traffic.hosts.{key}.name")
                self.hosts[key].name = name
                self.env[f"{key}.name"] = name
        for index, step in enumerate(self.doc["steps"]):
            self._run_step(index, step)
        self._place_noise()
        frames = self.trace.finish()
        return frames, self._facts(frames)

    def _new_ip(self, fixed: str | None, where: str) -> str:
        if fixed:
            ip = fixed
            if ipaddress.IPv4Address(ip) not in self.net:
                raise RecipeError(f"{where}: {ip} is not in the network {self.net}")
        else:
            hosts = self.net.num_addresses - 2
            while True:
                ip = str(self.net.network_address + self.rng.randrange(2, hosts))
                if ip not in self.used_ips:
                    break
        if ip in self.used_ips:
            raise RecipeError(f"{where}: two hosts have the IP {ip}")
        self.used_ips.add(ip)
        return ip

    def _new_mac(self, vendor: str) -> str:
        while True:
            mac = OUIS[vendor] + ":" + ":".join(f"{self.rng.randrange(256):02x}" for _ in range(3))
            if mac not in self.used_macs:
                self.used_macs.add(mac)
                return mac

    def _internet_ip(self) -> str:
        while True:
            net = self.rng.choice(INTERNET_NETS)
            ip = str(net.network_address + self.rng.randrange(2, 254))
            if ip not in self.used_ips:
                self.used_ips.add(ip)
                return ip

    def _make_hosts(self) -> None:
        specs = self.doc.get("hosts") or {}
        gateway_spec = specs.get("gateway", {})
        last = self.net.num_addresses - 2
        gateway_ip = gateway_spec.get("ip") or str(self.net.network_address + self.rng.choice((1, last)))
        self.gateway = Host("gateway", self._new_ip(gateway_ip, "traffic.hosts.gateway"), self._new_mac("Cisco"),
                            "Cisco", "cisco")
        self.gateway.ident = self.rng.randrange(0x10000)
        self.hosts["gateway"] = self.gateway
        for key, spec in specs.items():
            if key == "gateway":
                continue
            where = f"traffic.hosts.{key}"
            vendor = spec.get("vendor") or self.rng.choice(sorted(VENDORS))
            os_name = spec.get("os") or VENDOR_OS.get(vendor) or self.rng.choice(("windows", "linux"))
            if spec.get("internet"):
                ip = spec.get("ip") or self._internet_ip()
                if spec.get("ip"):
                    if ipaddress.IPv4Address(ip) in self.net or ipaddress.IPv4Address(ip).is_private:
                        raise RecipeError(f"{where}: an internet host needs a public IP, not {ip}")
                    self.used_ips.add(ip)
                host = Host(key, ip, self.gateway.mac, vendor, os_name, internet=True,
                            hops=spec.get("hops") or self.rng.randint(5, 11))
            else:
                mac = spec.get("mac")
                if mac:
                    if not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
                        raise RecipeError(f"{where}: mac must look like 00:50:56:ab:cd:ef (lower case)")
                    self.used_macs.add(mac)
                host = Host(key, self._new_ip(spec.get("ip"), where), mac or self._new_mac(vendor), vendor, os_name)
            host.ident = self.rng.randrange(0x10000)
            self.hosts[key] = host

    def _make_values(self) -> None:
        for name, spec in (self.doc.get("values") or {}).items():
            where = f"traffic.values.{name}"
            kind, arg = next(iter(spec.items()))
            if kind == "pick":
                value = self.rng.choice(arg)
            elif kind == "words":
                value = self.rng.choice(WORDS[arg])
            elif kind == "number":
                value = str(self.rng.randint(arg[0], arg[1]))
            elif kind == "text":
                value = self.render(arg, self.env, where)
            elif kind == "base64":
                value = base64.b64encode(self.render(arg, self.env, where).encode("latin-1")).decode("ascii")
            else:
                value = self.rng.randbytes(arg).hex()
            self.env[name] = value

    # ---------- templates

    def render(self, text, env: dict[str, str], where: str) -> str:
        if not isinstance(text, str):
            if isinstance(text, int) and not isinstance(text, bool):
                return str(text)
            raise RecipeError(f"{where}: must be text")
        if len(text) > MAX_TEXT:
            raise RecipeError(f"{where}: longer than {MAX_TEXT} characters")

        def swap(match: re.Match) -> str:
            token = match.group(0)
            if token == "{{":
                return "{"
            if token == "}}":
                return "}"
            name = match.group(1)
            if name not in env:
                if name.split(".")[0] in self.hosts and name.endswith(".name"):
                    raise RecipeError(f"{where}: {{{name}}} has no name; give that host a name")
                raise RecipeError(f"{where}: {{{name}}} is not a value, a host property or n")
            return env[name]

        out = TOKEN.sub(swap, text)
        rest = TOKEN.sub("", text)
        if "{" in rest or "}" in rest:
            raise RecipeError(f"{where}: a {{ or }} that is not a {{name}} (write {{{{ or }}}} for a brace)")
        return out

    def number(self, value, ctx: _Ctx, key: str, low: int, high: int) -> int:
        where = f"{ctx.where}.{key}"
        if isinstance(value, list) and _count_ok(value, low, high):
            return self.rng.randint(value[0], value[1])
        if isinstance(value, str):
            value = self.render(value, ctx.env, where)
            if not value.isdigit():
                raise RecipeError(f"{where}: {value!r} is not a whole number")
            value = int(value)
        if not _whole(value, low, high):
            raise RecipeError(f"{where}: must be a whole number from {low} to {high}")
        return value

    def text(self, ctx: _Ctx, key: str, default: str | None = None) -> str:
        if key not in ctx.step:
            if default is None:
                raise RecipeError(f"{ctx.where}: {key} is missing")
            return default
        return self.render(ctx.step[key], ctx.env, f"{ctx.where}.{key}")

    def host(self, ctx: _Ctx, key: str, default: str | None = None) -> Host:
        name = ctx.step.get(key, default)
        if name not in self.hosts:
            raise RecipeError(f"{ctx.where}: {key} names no host ({name!r}); the hosts are "
                              f"{', '.join(sorted(self.hosts))}")
        return self.hosts[name]

    def ip_text(self, value: str, where: str) -> str:
        try:
            return str(ipaddress.IPv4Address(value))
        except ValueError as error:
            raise RecipeError(f"{where}: {value!r} is not an IPv4 address") from error

    # ---------- frames

    def _count_frame(self) -> None:
        self.frames_made += 1
        if self.frames_made > MAX_FRAMES:
            raise RecipeError(f"traffic: more than {MAX_FRAMES} frames; use fewer repeats")

    def label(self, frame: Frame, ctx: _Ctx | None, name: str) -> Frame:
        if ctx is None:
            return frame
        key = ctx.prefix + name
        frame.label = key
        self.labels[key] = frame
        self.steps_of[key] = ctx.step.get("name", "")
        return frame

    def emit(self, at: int, src: Host, dst: Host, proto: int, inner: L.Built, protocol: str, info: str,
             ctx: _Ctx | None, name: str, ip_src: str | None = None, ip_dst: str | None = None,
             eth_dst: str | None = None, ttl: int | None = None) -> Frame:
        """One IPv4 frame from src to dst, as seen on the local network."""
        self._count_frame()
        if src.internet and dst.internet:
            raise RecipeError(f"{ctx.where if ctx else 'noise'}: two internet hosts never talk on this network")
        if ttl is None:
            ttl = src.ttl - src.hops if src.internet else src.ttl
        ip_src = ip_src or src.ip
        ip_dst = ip_dst or dst.ip
        packet = L.ipv4(ip_src, ip_dst, proto, inner, ttl=ttl, ident=src.next_ident())
        eth_src = self.gateway.mac if src.internet else src.mac
        eth_dst = eth_dst or (self.gateway.mac if dst.internet else dst.mac)
        built = L.ethernet(eth_src, eth_dst, L.ETHERTYPE_IPV4, packet)
        frame = Frame(number=0, time_us=at, data=built.data, source=ip_src, destination=ip_dst,
                      protocol=protocol, info=info, fields=built.fields)
        self.trace.add(frame)
        return self.label(frame, ctx, name)

    def rtt(self, a: Host, b: Host) -> int:
        """Round trip time in microseconds: fast on the LAN, slower to the internet."""
        if a.internet or b.internet:
            return self.rng.randrange(12_000, 70_000)
        return self.rng.randrange(150, 1_500)

    # ---------- steps

    def _run_step(self, index: int, step: dict) -> None:
        name = step.get("name") or f"step{index + 1}"
        where = f"traffic.steps[{index + 1}] ({name})"
        base = _Ctx(step, where, f"{name}.", dict(self.env))
        times = self.number(step.get("repeat", 1), base, "repeat", 1, MAX_REPEAT)
        for n in range(1, times + 1):
            env = {**self.env, "n": str(n)}
            prefix = f"{name}." if n == 1 else f"{name}#{n}."
            ctx = _Ctx(step, where, prefix, env)
            gap = step.get("gap_ms")
            gap_ms = self.number(gap, ctx, "gap_ms", 0, 600_000) if gap is not None else self.rng.randrange(20, 600)
            self.clock += gap_ms * 1000
            getattr(self, "_do_" + step["do"])(ctx)

    def _do_noise(self, ctx: _Ctx) -> None:
        count = self.number(ctx.step["count"], ctx, "count", 1, 200)
        self.noise.append((count, list(ctx.step.get("kinds", NOISE_KINDS))))

    def _do_arp(self, ctx: _Ctx) -> None:
        asker, owner = self.host(ctx, "from"), self.host(ctx, "to")
        if asker.internet or owner.internet:
            raise RecipeError(f"{ctx.where}: ARP only works between hosts on the local network")
        self._count_frame()
        request = arp_frame(self.trace, self.clock, REQUEST, asker.mac, asker.ip, ZERO_MAC, owner.ip, BROADCAST_MAC)
        self.label(request, ctx, "request")
        if ctx.step.get("answered", True):
            self.clock += self.rtt(asker, owner)
            self._count_frame()
            reply = arp_frame(self.trace, self.clock, REPLY, owner.mac, owner.ip, asker.mac, asker.ip, asker.mac)
            self.label(reply, ctx, "reply")

    def _echo(self, at: int, src: Host, dst: Host, request: bool, ident: int, seq: int, payload: bytes, ttl: int,
              ctx: _Ctx | None, name: str) -> Frame:
        rest = struct.pack("!HH", ident, seq)
        extra = [Field("icmp.ident", 4, 2, str(ident)), Field("icmp.seq", 6, 2, str(seq))]
        inner = L.icmp(8 if request else 0, 0, rest, L.raw(payload), extra)
        info = f"Echo (ping) {'request' if request else 'reply'}  id=0x{ident:04x}, seq={seq}, ttl={ttl}"
        return self.emit(at, src, dst, L.PROTO_ICMP, inner, "ICMP", info, ctx, name, ttl=ttl)

    def _ping_payload(self, host: Host) -> bytes:
        if host.os == "windows":
            return b"abcdefghijklmnopqrstuvwabcdefghi"
        return self.rng.randbytes(8) + bytes(range(0x10, 0x38))

    def _reply_ttl(self, host: Host) -> int:
        return host.ttl - host.hops if host.internet else host.ttl

    def _do_ping(self, ctx: _Ctx) -> None:
        src, dst = self.host(ctx, "from"), self.host(ctx, "to")
        count = self.number(ctx.step.get("count", 4), ctx, "count", 1, MAX_REPEAT)
        ident = 1 if src.os == "windows" else self.rng.randrange(1, 0x10000)
        payload = self._ping_payload(src)
        for seq in range(1, count + 1):
            self._echo(self.clock, src, dst, True, ident, seq, payload, src.ttl, ctx, f"request{seq}")
            if ctx.step.get("answered", True):
                back = self.clock + self.rtt(src, dst)
                self._echo(back, dst, src, False, ident, seq, payload, self._reply_ttl(dst), ctx, f"reply{seq}")
            self.clock += self.rng.randrange(995_000, 1_010_000)

    def _router(self, target: Host, hop: int) -> Host:
        """Hop 1 is the gateway; the rest are made-up routers on the way."""
        if hop == 1:
            return self.gateway
        while len(target.routers) < hop - 1:
            ip = str(ROUTER_NET.network_address + self.rng.randrange(1, ROUTER_NET.num_addresses - 1))
            target.routers.append(ip)
        router = Host(f"router{hop}", target.routers[hop - 2], self.gateway.mac, "Cisco", "cisco", internet=True,
                      hops=hop - 1)
        return router

    def _do_traceroute(self, ctx: _Ctx) -> None:
        src, dst = self.host(ctx, "from"), self.host(ctx, "to")
        probes = self.number(ctx.step.get("probes", 3), ctx, "probes", 1, 3)
        last = dst.hops + 1 if dst.internet else 1
        ident = 1 if src.os == "windows" else self.rng.randrange(1, 0x10000)
        payload = bytes(64) if src.os == "windows" else self.rng.randbytes(8) + bytes(range(0x10, 0x38))
        seq = 0
        for hop in range(1, last + 1):
            for probe in range(1, probes + 1):
                seq += 1
                sent = self._echo(self.clock, src, dst, True, ident, seq, payload, hop, ctx, f"probe{hop}-{probe}")
                back = self.clock + self.rtt(src, dst) * hop // max(1, last)
                if hop < last:
                    router = self._router(dst, hop)
                    # Time exceeded carries the start of the packet that died: its IP header + 8 bytes.
                    original = sent.data[14:14 + 28]
                    original = original[:8] + bytes([1]) + original[9:]   # TTL was 1 when it died
                    inner = L.icmp(11, 0, bytes(4), L.raw(original))
                    self.emit(back, router, src, L.PROTO_ICMP, inner, "ICMP",
                              "Time-to-live exceeded (Time to live exceeded in transit)", ctx, f"hop{hop}-{probe}",
                              ttl=255 - (hop - 1))
                else:
                    self._echo(back, dst, src, False, ident, seq, payload, self._reply_ttl(dst), ctx,
                               f"hop{hop}-{probe}")
                self.clock += self.rng.randrange(2_000, 30_000)
            self.clock += self.rng.randrange(200_000, 900_000)

    def _payload(self, message: dict, ctx: _Ctx, where: str) -> L.Built:
        if "hex" in message:
            text = self.render(message["hex"], ctx.env, f"{where}.hex")
            try:
                data = bytes.fromhex(text)
            except ValueError as error:
                raise RecipeError(f"{where}.hex: not hex bytes") from error
        else:
            data = self.render(message["data"], ctx.env, f"{where}.data").encode("latin-1", errors="replace")
        if len(data) > MAX_PAYLOAD:
            raise RecipeError(f"{where}: {len(data)} bytes; one message can hold at most {MAX_PAYLOAD}")
        marks = [(name, self.render(text, ctx.env, f"{where}.marks.{name}"))
                 for name, text in (message.get("marks") or {}).items()]
        try:
            return P.text_payload(data, marks)
        except ValueError as error:
            raise RecipeError(f"{where}.marks: {error}") from error

    def _info(self, message: dict, data: bytes, ctx: _Ctx, where: str) -> str | None:
        if "info" in message:
            return self.render(message["info"], ctx.env, f"{where}.info")[:200]
        if "data" in message:
            line = data.split(b"\r\n")[0].split(b"\n")[0].decode("latin-1")
            return line[:120] if line.isprintable() and line else None
        return None

    def _do_udp(self, ctx: _Ctx) -> None:
        client, server = self.host(ctx, "from"), self.host(ctx, "to")
        dport = self.number(ctx.step["port"], ctx, "port", 1, 65535)
        sport = self.number(ctx.step.get("sport", [49152, 65535]), ctx, "sport", 1, 65535)
        protocol = self.text(ctx, "protocol", "UDP")[:16]
        for number, message in enumerate(ctx.step["messages"], start=1):
            where = f"{ctx.where}.messages[{number}]"
            payload = self._payload(message, ctx, where)
            if message["from"] == "client":
                src, dst, sp, dp = client, server, sport, dport
            else:
                src, dst, sp, dp = server, client, dport, sport
            inner = L.udp(src.ip, dst.ip, sp, dp, payload)
            info = self._info(message, payload.data, ctx, where) or f"{sp} → {dp} Len={len(payload.data)}"
            self.emit(self.clock, src, dst, L.PROTO_UDP, inner, protocol, info, ctx,
                      message.get("name") or f"data{number}")
            self.clock += self.rtt(client, server) + self.rng.randrange(100, 5_000)

    # TCP: handshake, messages, close. Used by tcp, http and tls.
    def _tcp(self, ctx: _Ctx, client: Host, server: Host, dport: int, sport: int, protocol: str,
             messages: list[tuple[str, L.Built, str | None, str | None]], open_how: str, close: str) -> None:
        rtt = self.rtt(client, server)
        seq = {"client": self.rng.randrange(1, 2**32), "server": self.rng.randrange(1, 2**32)}
        first = dict(seq)
        hosts = {"client": client, "server": server}
        ports = {"client": sport, "server": dport}
        window = {"client": 64240, "server": 65160}

        def send(side: str, flags: int, payload: L.Built, name: str, info: str | None = None,
                 proto_col: str = "TCP", mss: int | None = None) -> None:
            other = "server" if side == "client" else "client"
            ack = seq[other] if flags & L.ACK else 0
            inner = L.tcp(hosts[side].ip, hosts[other].ip, ports[side], ports[other], seq[side], ack, flags,
                          payload, window=window[side], mss=mss)
            if info is None:
                rel_seq = (seq[side] - first[side]) & 0xFFFFFFFF
                rel_ack = (ack - first[other]) & 0xFFFFFFFF if flags & L.ACK else 0
                info = (f"{ports[side]} → {ports[other]} [{L.flag_text(flags)}] Seq={rel_seq}"
                        + (f" Ack={rel_ack}" if flags & L.ACK else "")
                        + f" Win={window[side]} Len={len(payload.data)}" + (f" MSS={mss}" if mss else ""))
            self.emit(self.clock, hosts[side], hosts[other], L.PROTO_TCP, inner, proto_col, info, ctx, name)
            seq[side] = (seq[side] + len(payload.data) + (1 if flags & (L.SYN | L.FIN) else 0)) & 0xFFFFFFFF

        empty = L.raw(b"")
        send("client", L.SYN, empty, "syn", mss=1460)
        if open_how == "filtered":
            self.clock += 1_000_000
            seq["client"] = first["client"]
            send("client", L.SYN, empty, "syn-retry", mss=1460)
            return
        self.clock += rtt
        if open_how == "refused":
            seq["server"] = 0
            first["server"] = 0
            send("server", L.RST | L.ACK, empty, "rst")
            return
        send("server", L.SYN | L.ACK, empty, "syn-ack", mss=1460)
        self.clock += self.rng.randrange(30, 300)
        send("client", L.ACK, empty, "ack")
        for number, (side, payload, info, name) in enumerate(messages, start=1):
            self.clock += self.rng.randrange(200, 3_000) if side == "client" else rtt + self.rng.randrange(100, 8_000)
            send(side, L.PSH | L.ACK, payload, name or f"data{number}", info, protocol if info else "TCP")
            following = messages[number][0] if number < len(messages) else None
            if following != ("server" if side == "client" else "client"):
                self.clock += rtt // 2
                send("server" if side == "client" else "client", L.ACK, empty, f"ack{number}")
        self.clock += self.rng.randrange(1_000, 50_000)
        if close == "rst":
            send("client", L.RST | L.ACK, empty, "rst")
        elif close in ("fin", "server-fin"):
            closer, other = ("client", "server") if close == "fin" else ("server", "client")
            send(closer, L.FIN | L.ACK, empty, "fin")
            self.clock += rtt
            send(other, L.FIN | L.ACK, empty, "fin-ack")
            self.clock += self.rng.randrange(30, 300)
            send(closer, L.ACK, empty, "last-ack")

    def _ports(self, ctx: _Ctx, default_port: int | None) -> tuple[int, int]:
        port = ctx.step.get("port", default_port)
        dport = self.number(port, ctx, "port", 1, 65535)
        sport = self.number(ctx.step.get("sport", [49152, 65535]), ctx, "sport", 1, 65535)
        return dport, sport

    def _do_tcp(self, ctx: _Ctx) -> None:
        client, server = self.host(ctx, "from"), self.host(ctx, "to")
        dport, sport = self._ports(ctx, None)
        protocol = self.text(ctx, "protocol", "TCP")[:16]
        messages = []
        for number, message in enumerate(ctx.step.get("messages") or [], start=1):
            where = f"{ctx.where}.messages[{number}]"
            payload = self._payload(message, ctx, where)
            messages.append((message["from"], payload, self._info(message, payload.data, ctx, where),
                             message.get("name")))
        self._tcp(ctx, client, server, dport, sport, protocol, messages, ctx.step.get("open", "handshake"),
                  ctx.step.get("close", "fin"))

    def _headers(self, ctx: _Ctx, key: str, defaults: list[tuple[str, str]]) -> list[tuple[str, str]]:
        given = [(name, self.render(value, ctx.env, f"{ctx.where}.{key}.{name}"))
                 for name, value in (ctx.step.get(key) or {}).items()]
        names = {name.lower() for name, _ in given}
        out = [(name, value) for name, value in defaults if name.lower() not in names] + given
        for name, value in out:
            if "\r" in value or "\n" in value or ":" in name:
                raise RecipeError(f"{ctx.where}.{key}: header {name!r} can't hold a line break")
        return out

    def _marked(self, built: L.Built, ctx: _Ctx, key: str) -> L.Built:
        marks = [(name, self.render(text, ctx.env, f"{ctx.where}.{key}.{name}"))
                 for name, text in (ctx.step.get(key) or {}).items()]
        try:
            return L.Built(built.data, built.fields + L.text_fields(built.data, marks))
        except ValueError as error:
            raise RecipeError(f"{ctx.where}.{key}: {error}") from error

    def _do_http(self, ctx: _Ctx) -> None:
        client, server = self.host(ctx, "from"), self.host(ctx, "to")
        dport, sport = self._ports(ctx, 80)
        method = self.text(ctx, "method", "GET").upper()
        if not re.fullmatch(r"[A-Z]{3,10}", method):
            raise RecipeError(f"{ctx.where}.method: {method!r} is not an HTTP method")
        path = self.text(ctx, "path", "/")
        if not path.startswith("/") or " " in path or len(path) > 500:
            raise RecipeError(f"{ctx.where}.path: must start with / and have no spaces")
        host = self.text(ctx, "host", server.name or server.ip)
        body = self.text(ctx, "body", "").encode("latin-1", errors="replace")
        agent = self.rng.choice(WORDS["user_agents"])
        request = P.http_request(method, path, self._headers(ctx, "headers", [
            ("Host", host), ("User-Agent", agent), ("Accept", "*/*")]), body)
        request = self._marked(request, ctx, "marks")

        status = self.number(ctx.step.get("status", 200), ctx, "status", 100, 599)
        reason = self.text(ctx, "reason", P.REASONS.get(status, "Unknown"))
        title = path.split("?")[0].strip("/").split("/")[-1] or "home"
        default_body = (f"<html><head><title>{title}</title></head><body><h1>{title}</h1></body></html>\n"
                        if status == 200 else "")
        response_body = self.text(ctx, "response_body", default_body).encode("latin-1", errors="replace")
        defaults = [("Server", self.rng.choice(WORDS["web_servers"]))]
        if response_body:
            defaults.append(("Content-Type", "text/html; charset=UTF-8"))
        response = P.http_response(status, reason, self._headers(ctx, "response_headers", defaults), response_body)
        response = self._marked(response, ctx, "response_marks")
        for built in (request, response):
            if len(built.data) > MAX_PAYLOAD:
                raise RecipeError(f"{ctx.where}: an HTTP message is {len(built.data)} bytes; "
                                  f"the most is {MAX_PAYLOAD}")
        content = dict((n.lower(), v) for n, v in self._headers(ctx, "response_headers", defaults))
        kind = f"  ({content['content-type'].split(';')[0]})" if "content-type" in content else ""
        messages = [
            ("client", request, f"{method} {path} HTTP/1.1", "request"),
            ("server", response, f"HTTP/1.1 {status} {reason}{kind}", "response"),
        ]
        self._tcp(ctx, client, server, dport, sport, "HTTP", messages, "handshake", ctx.step.get("close", "fin"))

    def _do_dns(self, ctx: _Ctx) -> None:
        client = self.host(ctx, "from")
        server = self.host(ctx, "server", "gateway")
        name = self.text(ctx, "query").strip(".").lower()
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", name) or len(name) > 200:
            raise RecipeError(f"{ctx.where}.query: {name!r} is not a DNS name like www.example.com")
        self.queried.add(name)
        nxdomain = bool(ctx.step.get("nxdomain", False))
        answer = None
        if not nxdomain:
            if "answer" in ctx.step:
                answer = self.ip_text(self.text(ctx, "answer"), f"{ctx.where}.answer")
            else:
                named = [h for h in self.hosts.values() if h.name.lower() == name]
                if not named:
                    raise RecipeError(f"{ctx.where}: give an answer (no host is named {name})")
                answer = named[0].ip
        ttl = self.number(ctx.step.get("ttl", [60, 3600]), ctx, "ttl", 0, 604800)
        ident = self.rng.randrange(0x10000)
        sport = self.rng.randrange(49152, 65536)
        query = L.udp(client.ip, server.ip, sport, 53, P.dns(ident, name, False))
        self.emit(self.clock, client, server, L.PROTO_UDP, query, "DNS", f"Standard query 0x{ident:04x} A {name}",
                  ctx, "query")
        self.clock += self.rtt(client, server) + self.rng.randrange(200, 20_000)
        reply = L.udp(server.ip, client.ip, 53, sport, P.dns(ident, name, True, answer, ttl, nxdomain))
        info = (f"Standard query response 0x{ident:04x} No such name A {name}" if nxdomain
                else f"Standard query response 0x{ident:04x} A {name} A {answer}")
        self.emit(self.clock, server, client, L.PROTO_UDP, reply, "DNS", info, ctx, "response")

    def _do_dhcp(self, ctx: _Ctx) -> None:
        client = self.host(ctx, "client")
        server = self.host(ctx, "server", "gateway")
        if client.internet or server.internet:
            raise RecipeError(f"{ctx.where}: DHCP only works on the local network")
        lease = self.number(ctx.step.get("lease", 86400), ctx, "lease", 60, 31_536_000)
        xid = self.rng.randrange(1, 2**32)
        mask = str(self.net.netmask)
        hostname = client.name.split(".")[0] if client.name else None
        common = {"subnet_mask": mask, "router": self.gateway.ip, "dns_server": server.ip, "lease": lease,
                  "server_id": server.ip}
        steps = (
            (1, client, "0.0.0.0", "255.255.255.255", BROADCAST_MAC,
             dict(hostname=hostname), "discover"),
            (2, server, server.ip, client.ip, client.mac,
             dict(your_ip=client.ip, **common), "offer"),
            (3, client, "0.0.0.0", "255.255.255.255", BROADCAST_MAC,
             dict(requested_ip=client.ip, server_id=server.ip, hostname=hostname), "request"),
            (5, server, server.ip, client.ip, client.mac,
             dict(your_ip=client.ip, **common), "ack"),
        )
        for message, src, ip_src, ip_dst, eth_dst, extra, name in steps:
            payload = P.dhcp(message, xid, client.mac, **extra)
            sport, dport = (68, 67) if src is client else (67, 68)
            inner = L.udp(ip_src, ip_dst, sport, dport, payload)
            dst = server if src is client else client
            info = f"DHCP {P.DHCP_NAMES[message]} - Transaction ID 0x{xid:08x}"
            self.emit(self.clock, src, dst, L.PROTO_UDP, inner, "DHCP", info, ctx, name,
                      ip_src=ip_src, ip_dst=ip_dst, eth_dst=eth_dst)
            self.clock += self.rng.randrange(500, 50_000)

    def _do_tls(self, ctx: _Ctx) -> None:
        client, server = self.host(ctx, "from"), self.host(ctx, "to")
        dport, sport = self._ports(ctx, 443)
        sni = self.text(ctx, "sni", server.name or "") or None
        if sni and not re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+", sni):
            raise RecipeError(f"{ctx.where}.sni: {sni!r} is not a host name")
        records = self.number(ctx.step.get("records", [2, 4]), ctx, "records", 1, 20)
        session = self.rng.randbytes(32)
        messages = [
            ("client", P.tls_client_hello(self.rng.randbytes(32), session, sni),
             "Client Hello" + (f" (SNI={sni})" if sni else ""), "client-hello"),
            ("server", P.tls_server_hello(self.rng.randbytes(32), session), "Server Hello, Server Hello Done",
             "server-hello"),
            ("client", P.tls_finish(self.rng.randbytes(65), self.rng.randbytes(40)),
             "Client Key Exchange, Change Cipher Spec, Encrypted Handshake Message", "client-finish"),
            ("server", P.tls_finish(None, self.rng.randbytes(40)), "Change Cipher Spec, Encrypted Handshake Message",
             "server-finish"),
        ]
        for number in range(1, records + 1):
            side = "client" if number % 2 else "server"
            size = self.rng.randrange(60, 400) if side == "client" else self.rng.randrange(200, 1300)
            messages.append((side, P.tls_app_data(self.rng.randbytes(size)), "Application Data", f"data{number}"))
        self._tcp(ctx, client, server, dport, sport, "TLSv1.2", messages, "handshake", ctx.step.get("close", "fin"))

    # ---------- noise: other hosts chatting, spread over the whole capture

    def _place_noise(self) -> None:
        if not self.noise:
            return
        end = max(self.clock, 5_000_000)
        if not self.noise_hosts:
            for _ in range(self.rng.randint(3, 5)):
                vendor = self.rng.choice(sorted(VENDORS))
                host = Host("noise", self._new_ip(None, "noise"), self._new_mac(vendor), vendor,
                            VENDOR_OS.get(vendor) or self.rng.choice(("windows", "linux")))
                host.ident = self.rng.randrange(0x10000)
                self.noise_hosts.append(host)
        domains = [d for d in WORDS["domains"] if d not in self.queried] or ["www.example.com"]
        for count, kinds in self.noise:
            for _ in range(count):
                at = self.rng.randrange(0, end)
                kind = self.rng.choice(kinds)
                who = self.rng.choice(self.noise_hosts)
                if kind == "arp":
                    other = self.rng.choice([h for h in self.noise_hosts if h is not who] + [self.gateway])
                    self._count_frame()
                    self._count_frame()
                    arp_frame(self.trace, at, REQUEST, who.mac, who.ip, ZERO_MAC, other.ip, BROADCAST_MAC)
                    arp_frame(self.trace, at + self.rtt(who, other), REPLY, other.mac, other.ip, who.mac, who.ip,
                              who.mac)
                elif kind == "dns":
                    name = self.rng.choice(domains)
                    ident = self.rng.randrange(0x10000)
                    sport = self.rng.randrange(49152, 65536)
                    answer = str(self.rng.choice(INTERNET_NETS).network_address + self.rng.randrange(2, 254))
                    gw = self.gateway
                    self.emit(at, who, gw, L.PROTO_UDP, L.udp(who.ip, gw.ip, sport, 53, P.dns(ident, name, False)),
                              "DNS", f"Standard query 0x{ident:04x} A {name}", None, "")
                    back = at + self.rng.randrange(1_000, 30_000)
                    self.emit(back, gw, who, L.PROTO_UDP,
                              L.udp(gw.ip, who.ip, 53, sport, P.dns(ident, name, True, answer, 300)),
                              "DNS", f"Standard query response 0x{ident:04x} A {name} A {answer}", None, "")
                else:
                    ident = self.rng.randrange(1, 0x10000)
                    payload = self._ping_payload(who)
                    self._echo(at, who, self.gateway, True, ident, 1, payload, who.ttl, None, "")
                    self._echo(at + self.rtt(who, self.gateway), self.gateway, who, False, ident, 1, payload, 255,
                               None, "")

    # ---------- facts

    def _frame(self, label, where: str) -> Frame:
        if not isinstance(label, str) or "." not in label:
            raise RecipeError(f"{where}: name a frame as step.label, like login.syn")
        frame = self.labels.get(label)
        if frame is None:
            step = label.split(".")[0]
            have = sorted(k for k in self.labels if k.split(".")[0] == step)
            raise RecipeError(f"{where}: no frame {label!r} in this capture"
                              + (f"; step {step} made {', '.join(have[:12])}" if have else f"; no step {step!r}"))
        return frame

    def _facts(self, frames: list[Frame]) -> dict[str, Fact]:
        out: dict[str, Fact] = {}
        for name, spec in self.doc["facts"].items():
            where = f"traffic.facts.{name}"
            kind = spec.get("kind", "number" if ("frame_number" in spec or "count" in spec) else "text")
            filter_text = self.render(spec["filter"], self.env, f"{where}.filter") if "filter" in spec else None
            if "frame_number" in spec:
                frame = self._frame(spec["frame_number"], f"{where}.frame_number")
                field_name = spec.get("field") or ("ip.src" if _has(frame, "ip.src") else frame.fields[0].name)
                if not _has(frame, field_name):
                    raise RecipeError(f"{where}: frame {spec['frame_number']} has no field {field_name}")
                fact = Fact(str(frame.number), frame.number, field_name, filter_text)
            elif "count" in spec:
                fact = Fact(str(self._count(frames, spec["count"])), filter=filter_text)
            elif "frame" in spec:
                frame = self._frame(spec["frame"], f"{where}.frame")
                if not _has(frame, spec["field"]):
                    have = sorted({f.name for f in frame.fields})
                    raise RecipeError(f"{where}: frame {spec['frame']} has no field {spec['field']} "
                                      f"(it has {', '.join(have)})")
                spots = [f for f in frame.fields if f.name == spec["field"]]
                spot = spots[0]
                value = self.render(spec["value"], self.env, f"{where}.value") if "value" in spec else spot.shows
                # A field can be there more than once (two form values): use the one that holds the value.
                spot = next((s for s in spots if _found_in(value, s, frame, kind)), spot)
                if not _found_in(value, spot, frame, kind):
                    raise RecipeError(f"{where}: {value!r} is not in {spec['field']} of frame {spec['frame']} "
                                      f"(it shows {spot.shows!r})")
                fact = Fact(value, frame.number, spec["field"], filter_text)
            else:
                fact = Fact(self.render(spec["value"], self.env, f"{where}.value"), filter=filter_text)
            _check_kind(fact.value, kind, spec.get("choices"), where)
            out[name] = fact
        return out

    def _count(self, frames: list[Frame], spec: dict) -> int:
        step, label, protocol = spec.get("step"), spec.get("label"), spec.get("protocol")
        total = 0
        for frame in frames:
            if protocol and frame.protocol.lower() != str(protocol).lower():
                continue
            if step and (not frame.label or self.steps_of.get(frame.label) != step):
                continue
            if label and not _label_matches(frame.label, label):
                continue
            total += 1
        return total


def _label_matches(frame_label: str, wanted: str) -> bool:
    """"syn" matches login.syn and scan#4.syn; "request*" also matches request1, request2 ..."""
    if not frame_label:
        return False
    name = frame_label.split(".", 1)[1]
    if wanted.endswith("*"):
        return name.startswith(wanted[:-1])
    return name == wanted


def _has(frame: Frame, name: str) -> bool:
    return any(f.name == name for f in frame.fields)


def _found_in(value: str, spot, frame: Frame, kind: str) -> bool:
    """Is the value really what the field holds? Same text, or inside the
    field's bytes, or inside base64 in the field (HTTP basic auth)."""
    if value == spot.shows or value.lower() == spot.shows.lower():
        return True
    raw = frame.data[spot.offset:spot.offset + spot.length]
    if kind == "number" and spot.shows.isdigit() and value.isdigit():
        return int(value) == int(spot.shows)
    if value and value.encode("latin-1", errors="replace") in raw:
        return True
    for word in raw.split():
        try:
            if value.encode("latin-1") in base64.b64decode(word, validate=True):
                return True
        except ValueError:
            continue
    return False


def _check_kind(value: str, kind: str, choices, where: str) -> None:
    if kind == "ip":
        try:
            ipaddress.IPv4Address(value)
        except ValueError as error:
            raise RecipeError(f"{where}: kind ip, but the value is {value!r}") from error
    elif kind == "mac" and not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", value):
        raise RecipeError(f"{where}: kind mac, but the value is {value!r}")
    elif kind == "number" and not value.isdigit():
        raise RecipeError(f"{where}: kind number, but the value is {value!r}")
    elif kind == "text":
        if not value.strip() or len(value) > 200:
            raise RecipeError(f"{where}: a text fact must be 1 to 200 characters")
        if choices and value not in choices:
            raise RecipeError(f"{where}: the value {value!r} is not one of the choices")


# ------------------------------------------------------------ as a scenario

def recipe_scenario(doc: dict) -> Scenario:
    """A checked recipe, wrapped as a Scenario, so exercises and the player
    treat it like a built-in one. Raises RecipeError for shape errors."""
    errors = check_recipe(doc)
    if errors:
        raise RecipeError("; ".join(errors))
    facts = []
    for name, spec in doc["facts"].items():
        counted = "frame_number" in spec or "count" in spec
        facts.append(FactSpec(
            name=name,
            kind=spec.get("kind", "number" if counted else "text"),
            about=spec.get("about", ""),
            example="",
            choices=tuple(spec.get("choices") or ()),
            located="frame" in spec or "frame_number" in spec,
        ))

    def build(rng: random.Random, _options: dict) -> tuple[list[Frame], dict[str, Fact]]:
        try:
            return Run(doc, rng).build()
        except RecipeError:
            raise
        except (ValueError, KeyError, TypeError, UnicodeError) as error:  # a bug or an odd value: say where
            raise RecipeError(f"traffic: could not build this capture ({error})") from error

    # A changed recipe comes with a new pack version, which already makes
    # open tries start again, so the tag only needs the engine's version.
    return Scenario(key="recipe", version=RECIPE_VERSION, title="Recipe",
                    about="Traffic described in the pack.", options=(), facts=tuple(facts), build=build)


# ------------------------------------------------------------ for authors

ETH_IP = ["eth.dst", "eth.src", "eth.type", "ip.len", "ip.id", "ip.ttl", "ip.proto", "ip.src", "ip.dst"]
TCP_FIELDS = ["tcp.srcport", "tcp.dstport", "tcp.seq_raw", "tcp.ack_raw", "tcp.flags", "tcp.window_size_value",
              "tcp.options.mss_val (SYN, SYN-ACK)", "tcp.payload"]
TCP_LABELS = ["syn", "syn-ack", "ack", "<message name> or data1, data2 ...", "ack1, ack2 ... (a bare ACK after "
              "message N)", "fin", "fin-ack", "last-ack", "rst (refused, or close: rst)", "syn-retry (filtered)"]
BLOCKS = {
    "arp": {"about": "from asks who has to's IP; to replies (unless answered: false). Local hosts only.",
            "labels": ["request", "reply"],
            "fields": ["eth.dst", "eth.src", "eth.type", "arp.opcode", "arp.src.hw_mac", "arp.src.proto_ipv4",
                       "arp.dst.hw_mac", "arp.dst.proto_ipv4"]},
    "ping": {"about": "ICMP echo, count times (default 4, 1 a second). answered: false = no replies.",
             "labels": ["request1, request2 ...", "reply1, reply2 ..."],
             "fields": ETH_IP + ["icmp.type", "icmp.code", "icmp.ident", "icmp.seq"]},
    "traceroute": {"about": "Windows tracert: echo requests with TTL 1, 2, 3 ... Hop 1 is the gateway, then "
                            "routers, then to answers. probes per hop: 1 to 3 (default 3).",
                   "labels": ["probe<hop>-<probe>, like probe1-1", "hop<hop>-<probe>: the answer (time exceeded "
                              "from a router, or the echo reply from to)"],
                   "fields": ETH_IP + ["icmp.type", "icmp.code", "icmp.ident (probes)", "icmp.seq (probes)"]},
    "udp": {"about": "UDP messages between from (client) and to (server) on port. Each message: from client or "
                     "server, data (text) or hex, optional name, info and marks.",
            "labels": ["<message name> or data1, data2 ..."],
            "fields": ETH_IP + ["udp.srcport", "udp.dstport", "udp.length", "+ your marks"]},
    "tcp": {"about": "A TCP connection: handshake (or open: refused / filtered), messages, close (fin, "
                     "server-fin, rst, none). protocol sets the Protocol column (FTP, Telnet ...).",
            "labels": TCP_LABELS, "fields": ETH_IP + TCP_FIELDS + ["+ your marks"]},
    "http": {"about": "One HTTP/1.1 request and response on its own TCP connection (port 80 unless set). "
                      "A form body (Content-Type application/x-www-form-urlencoded) gets urlencoded-form fields.",
             "labels": TCP_LABELS + ["request", "response"],
             "fields": ETH_IP + TCP_FIELDS + [
                 "http.request.method", "http.request.uri", "http.request.version",
                 *sorted(set(P.REQUEST_HEADER_FIELDS.values())), "http.file_data", "urlencoded-form.key",
                 "urlencoded-form.value", "http.response.version", "http.response.code", "http.response.phrase",
                 *sorted(set(P.RESPONSE_HEADER_FIELDS.values()) - set(P.REQUEST_HEADER_FIELDS.values())),
                 "+ your marks and response_marks"]},
    "dns": {"about": "A query for an A record from from to server (default the gateway), and the response. "
                     "answer is an IP (default: the host whose name is the query); nxdomain: true = no such name.",
            "labels": ["query", "response"],
            "fields": ETH_IP + ["udp.srcport", "udp.dstport", "dns.id", "dns.flags", "dns.flags.rcode (response)",
                                "dns.qry.name", "dns.qry.type", "dns.resp.ttl", "dns.a"]},
    "dhcp": {"about": "Discover, Offer, Request, ACK: client gets its own IP from server (default the gateway). "
                      "The offer and ACK carry mask, router, DNS server and lease.",
             "labels": ["discover", "offer", "request", "ack"],
             "fields": ETH_IP + ["dhcp.type", "dhcp.id", "dhcp.ip.your", "dhcp.ip.server", "dhcp.hw.mac_addr",
                                 "dhcp.option.dhcp", "dhcp.option.dhcp_server_id",
                                 "dhcp.option.requested_ip_address", "dhcp.option.ip_address_lease_time",
                                 "dhcp.option.subnet_mask", "dhcp.option.router", "dhcp.option.domain_name_server",
                                 "dhcp.option.hostname"]},
    "tls": {"about": "TLS 1.2 to port 443: Client Hello (SNI = sni, default to's name), Server Hello, the key "
                     "exchange, then records encrypted Application Data messages. Nothing inside can be read.",
            "labels": TCP_LABELS[:3] + ["client-hello", "server-hello", "client-finish", "server-finish",
                                        "data1, data2 ..."] + TCP_LABELS[4:-2],
            "fields": ETH_IP + TCP_FIELDS + ["tls.record.content_type", "tls.handshake.type",
                                             "tls.handshake.extensions_server_name", "tls.handshake.ciphersuite",
                                             "tls.app_data"]},
    "noise": {"about": "count (or [low, high]) bits of other traffic (kinds: arp, dns, ping) between other "
                       "hosts, spread over the whole capture. Its frames have no labels.",
              "labels": [], "fields": []},
}


def reference() -> dict:
    """Everything a recipe can use, for authors (learn repo schema/pcap-scenarios.json)."""
    return {
        "version": RECIPE_VERSION,
        "limits": {"hosts": MAX_HOSTS, "values": MAX_VALUES, "steps": MAX_STEPS, "repeat": MAX_REPEAT,
                   "facts": MAX_FACTS, "frames": MAX_FRAMES, "message_bytes": MAX_PAYLOAD,
                   "messages": MAX_MESSAGES, "template_characters": MAX_TEXT},
        "vendors": sorted(OUIS),
        "os": OS_TTL,
        "words": {name: list(words) for name, words in WORDS.items()},
        "blocks": {name: {"required": sorted(STEP_KEYS[name][0]), "optional": sorted(STEP_KEYS[name][1]),
                          **BLOCKS[name]} for name in STEP_KEYS},
        "common_step_keys": sorted(COMMON_STEP_KEYS),
    }
