# app/services/learn/netmap/readmap.py
#
# A "read" map: values, networks, devices and links, written as data.
# make(settings, seed) rolls one try: the values, then each network's
# address, then every device's addresses, then the facts questions use.
#
#   "values":   {"team": {"min": 101, "max": 114}, "size": {"pick": [24, 25, 26]}}
#   "networks": [{"id": "inside", "name": "Inside", "cidr": "192.168.{team}.0/{size}"}]
#   "devices":  [{"id": "pc2", "kind": "pc", "name": "PC-2", "at": [8, 7], "you": true,
#                 "ports": [{"net": "inside", "host": {"min": 10, "max": -2}}], "dns": "dns1"}]
#   "links":    [["pc2", "sw-in"]]
#
# A port's "host" is which address on its network:
#   1      the first address after the network address (often the gateway)
#   -1     the last usable address (just before the broadcast)
#   "{n}"  a value, the same way
#   {"min": 10, "max": -2}   a random free address in that span, new every try
# A "cidr" with host bits set (like 10.{a}.{b}.{c}/26) means "the network
# that holds this address", so random subnets need no maths from authors.

from __future__ import annotations

import ipaddress
import random

from .model import (
    COLS, DEVICE_KINDS, MAX_DEVICES, MAX_LINKS, MAX_NETWORKS, MAX_PORTS, MAX_VALUES, MAX_ZONES, NAME,
    ROUTING_KINDS, ROWS, SLUG, VALUE_SLOT, Device, Fact, Made, MapError, Port, cell_ok, is_int,
    text_errors, zone_at,
)

DEVICE_KEYS = {"id", "kind", "name", "at", "ports", "you", "gateway", "dns", "zone"}
PORT_KEYS = {"net", "host", "hide"}
NETWORK_KEYS = {"id", "name", "cidr"}
ZONE_KEYS = {"id", "name", "area"}


# ------------------------------------------------------------ values

def check_values(values, errors: list[str], where: str) -> None:
    if values is None:
        return
    if not isinstance(values, dict) or len(values) > MAX_VALUES:
        errors.append(f"{where}: values must be an object with at most {MAX_VALUES} names")
        return
    for name, spec in values.items():
        spot = f"{where} values.{name}"
        if not NAME.match(name) or len(name) > 30:
            errors.append(f"{spot}: a value name is lowercase letters, digits and _")
        if isinstance(spec, dict) and set(spec) == {"min", "max"}:
            if not (is_int(spec["min"]) and is_int(spec["max"]) and 0 <= spec["min"] <= spec["max"] <= 65535):
                errors.append(f"{spot}: min and max must be whole numbers 0 to 65535, min first")
        elif isinstance(spec, dict) and set(spec) == {"pick"}:
            pick = spec["pick"]
            if (not isinstance(pick, list) or not 1 <= len(pick) <= 50
                    or not all((is_int(v) and 0 <= v <= 65535) or (isinstance(v, str) and 1 <= len(v) <= 30
                                                                    and not VALUE_SLOT.search(v)) for v in pick)):
                errors.append(f"{spot}: pick must be a list of 1 to 50 whole numbers or short words")
        else:
            errors.append(f"{spot}: must be {{\"min\": a, \"max\": b}} or {{\"pick\": [...]}}")


def roll_values(values: dict | None, rng: random.Random) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, spec in (values or {}).items():
        if "pick" in spec:
            out[name] = str(rng.choice(spec["pick"]))
        else:
            out[name] = str(rng.randint(spec["min"], spec["max"]))
    return out


def fill(template: str, values: dict[str, str]) -> str:
    def one(match):
        name = match.group(1)
        if name not in values:
            raise MapError(f"{{{name}}} is not one of the values")
        return values[name]
    return VALUE_SLOT.sub(one, template)


def _slots_ok(text: str, values: dict | None, errors: list[str], spot: str) -> None:
    for name in VALUE_SLOT.findall(text):
        if name not in (values or {}):
            errors.append(f"{spot}: {{{name}}} is not one of the values")


# ------------------------------------------------------------ zones

def check_zones(zones, errors: list[str], where: str) -> list[dict]:
    if not isinstance(zones, list) or not 1 <= len(zones) <= MAX_ZONES:
        errors.append(f"{where}: zones must be a list of 1 to {MAX_ZONES}")
        return []
    taken: dict[tuple[int, int], str] = {}
    clean: list[dict] = []
    for index, zone in enumerate(zones):
        spot = f"{where} zone {index + 1}"
        if not isinstance(zone, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(zone) - ZONE_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        zid = zone.get("id")
        if not isinstance(zid, str) or not SLUG.match(zid) or len(zid) > 30:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
            continue
        spot = f"{where} zone {zid}"
        text_errors(zone.get("name"), "name", 1, 24, errors, spot)
        area = zone.get("area")
        if not (isinstance(area, list) and len(area) == 4 and all(is_int(v) for v in area)
                and area[0] >= 0 and area[1] >= 0 and area[2] >= 1 and area[3] >= 1
                and area[0] + area[2] <= COLS and area[1] + area[3] <= ROWS):
            errors.append(f"{spot}: area must be [column, row, width, height] inside the {COLS} x {ROWS} grid")
            continue
        for col in range(area[0], area[0] + area[2]):
            for row in range(area[1], area[1] + area[3]):
                if (col, row) in taken:
                    errors.append(f"{spot}: its area overlaps zone {taken[(col, row)]}")
                    break
                taken[(col, row)] = zid
            else:
                continue
            break
        if any(z["id"] == zid for z in clean):
            errors.append(f"{spot}: id {zid!r} is used twice")
        clean.append({"id": zid, "name": zone.get("name"), "area": area})
    return clean


# ------------------------------------------------------------ checking the shape

def check_read_shape(doc: dict, where: str) -> list[str]:
    """Everything about a read map that doesn't need a try: fields, ids,
    references. Addresses are checked by making sample tries (check.py)."""
    errors: list[str] = []
    values = doc.get("values")
    check_values(values, errors, where)
    zones = check_zones(doc.get("zones"), errors, where)
    zone_ids = {z["id"] for z in zones}

    networks = doc.get("networks")
    net_ids: set[str] = set()
    if not isinstance(networks, list) or not 1 <= len(networks) <= MAX_NETWORKS:
        errors.append(f"{where}: networks must be a list of 1 to {MAX_NETWORKS}")
        networks = []
    for index, net in enumerate(networks):
        spot = f"{where} network {index + 1}"
        if not isinstance(net, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(net) - NETWORK_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        nid = net.get("id")
        if not isinstance(nid, str) or not SLUG.match(nid) or len(nid) > 30:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
            continue
        if nid in net_ids:
            errors.append(f"{spot}: id {nid!r} is used twice")
        net_ids.add(nid)
        spot = f"{where} network {nid}"
        text_errors(net.get("name"), "name", 1, 30, errors, spot)
        cidr = net.get("cidr")
        if not isinstance(cidr, str) or not 9 <= len(cidr) <= 60:
            errors.append(f"{spot}: cidr must be text like 192.168.{{team}}.0/24")
        else:
            _slots_ok(cidr, values, errors, f"{spot} cidr")

    devices = doc.get("devices")
    dev_ids: set[str] = set()
    cells: dict[tuple[int, int], str] = {}
    if not isinstance(devices, list) or not 1 <= len(devices) <= MAX_DEVICES:
        errors.append(f"{where}: devices must be a list of 1 to {MAX_DEVICES}")
        devices = []
    you = 0
    for index, dev in enumerate(devices):
        spot = f"{where} device {index + 1}"
        if not isinstance(dev, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(dev) - DEVICE_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        did = dev.get("id")
        if not isinstance(did, str) or not SLUG.match(did) or len(did) > 30:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
            continue
        if did in dev_ids:
            errors.append(f"{spot}: id {did!r} is used twice")
        dev_ids.add(did)
        spot = f"{where} device {did}"
        if dev.get("kind") not in DEVICE_KINDS:
            errors.append(f"{spot}: kind must be one of {list(DEVICE_KINDS)}")
        text_errors(dev.get("name"), "name", 1, 30, errors, spot)
        if isinstance(dev.get("name"), str):
            _slots_ok(dev["name"], values, errors, f"{spot} name")
        if not cell_ok(dev.get("at")):
            errors.append(f"{spot}: at must be [column, row], column 0 to {COLS - 1}, row 0 to {ROWS - 1}")
        else:
            cell = tuple(dev["at"])
            if cell in cells:
                errors.append(f"{spot}: shares its cell with {cells[cell]}")
            cells[cell] = did
        if dev.get("zone") is not None and dev["zone"] not in zone_ids:
            errors.append(f"{spot}: zone {dev['zone']!r} is not one of the zones")
        if dev.get("you") is not None and not isinstance(dev["you"], bool):
            errors.append(f"{spot}: you must be true or false")
        you += dev.get("you") is True
        ports = dev.get("ports", [])
        if not isinstance(ports, list) or len(ports) > MAX_PORTS:
            errors.append(f"{spot}: ports must be a list of at most {MAX_PORTS}")
            continue
        seen_nets: set[str] = set()
        for pindex, port in enumerate(ports):
            pspot = f"{spot} port {pindex + 1}"
            if not isinstance(port, dict):
                errors.append(f"{pspot}: not an object")
                continue
            extra = set(port) - PORT_KEYS
            if extra:
                errors.append(f"{pspot}: unknown fields {sorted(extra)}")
            if port.get("net") not in net_ids:
                errors.append(f"{pspot}: net must be one of the networks")
            elif port["net"] in seen_nets:
                errors.append(f"{pspot}: two ports on network {port['net']}")
            else:
                seen_nets.add(port["net"])
            host = port.get("host")
            if is_int(host):
                if host == 0:
                    errors.append(f"{pspot}: host 0 is the network address; use 1 or more, or -1 for the last")
            elif isinstance(host, str):
                if not VALUE_SLOT.fullmatch(host):
                    errors.append(f"{pspot}: host text must be one value, like \"{{team}}\"")
                else:
                    _slots_ok(host, values, errors, pspot)
            elif isinstance(host, dict) and set(host) == {"min", "max"} and is_int(host["min"]) and is_int(host["max"]):
                if host["min"] == 0 or host["max"] == 0:
                    errors.append(f"{pspot}: 0 is the network address; start at 1, or count back from -1")
            else:
                errors.append(f"{pspot}: host must be a number (1 = first, -1 = last), \"{{value}}\" "
                              "or {\"min\": a, \"max\": b}")
            if port.get("hide") is not None and not isinstance(port["hide"], bool):
                errors.append(f"{pspot}: hide must be true or false")
    if you > 1:
        errors.append(f"{where}: only one device can be \"you\"")
    for dev in devices:
        if not isinstance(dev, dict) or not isinstance(dev.get("id"), str):
            continue
        for ref in ("gateway", "dns"):
            if dev.get(ref) is not None and dev[ref] not in dev_ids:
                errors.append(f"{where} device {dev['id']}: {ref} {dev[ref]!r} is not a device")

    links = doc.get("links", [])
    if not isinstance(links, list) or len(links) > MAX_LINKS:
        errors.append(f"{where}: links must be a list of at most {MAX_LINKS}")
        links = []
    pairs: set[frozenset] = set()
    for index, link in enumerate(links):
        spot = f"{where} link {index + 1}"
        if (not isinstance(link, list) or len(link) != 2 or not all(isinstance(x, str) for x in link)
                or link[0] == link[1]):
            errors.append(f"{spot}: a link is [\"device-a\", \"device-b\"]")
            continue
        for end in link:
            if end not in dev_ids:
                errors.append(f"{spot}: {end!r} is not a device")
        pair = frozenset(link)
        if pair in pairs:
            errors.append(f"{spot}: {link[0]} and {link[1]} are linked twice")
        pairs.add(pair)
    if doc.get("show_prefix") is not None and not isinstance(doc["show_prefix"], bool):
        errors.append(f"{where}: show_prefix must be true or false")
    return errors


# ------------------------------------------------------------ one try

def _network(cidr: str) -> ipaddress.IPv4Network:
    try:
        net = ipaddress.IPv4Network(cidr, strict=False)
    except ValueError as error:
        raise MapError(f"{cidr} is not a network like 192.168.1.0/24") from error
    if not 8 <= net.prefixlen <= 30:
        raise MapError(f"{cidr}: the prefix must be /8 to /30")
    return net


def _offset(number: int, size: int) -> int:
    """1 = first usable, -1 = last usable (size - 2), as an offset from the network address."""
    return number if number > 0 else size - 1 + number


def make(settings: dict, seed: int) -> Made:
    """One try of a read map. Same seed, same map."""
    rng = random.Random(seed)
    values = roll_values(settings.get("values"), rng)
    zones = settings.get("zones") or []

    networks: dict[str, dict] = {}
    for net in settings["networks"]:
        real = _network(fill(net["cidr"], values))
        networks[net["id"]] = {"name": net["name"], "net": real, "taken": set()}

    def take(net_id: str, offset: int, where: str) -> str:
        entry = networks[net_id]
        size = entry["net"].num_addresses
        if not 1 <= offset <= size - 2:
            raise MapError(f"{where}: host {offset} is outside {entry['net']} (1 to {size - 2})")
        if offset in entry["taken"]:
            raise MapError(f"{where}: {entry['net'].network_address + offset} is used twice")
        entry["taken"].add(offset)
        return str(entry["net"].network_address + offset)

    # Fixed addresses first, then random ones, so a random pick never
    # takes an address that is written down for another device.
    picked: dict[tuple[str, int], str] = {}
    for fixed_pass in (True, False):
        for dev in settings["devices"]:
            for index, port in enumerate(dev.get("ports", [])):
                host = port["host"]
                where = f"device {dev['id']}"
                size = networks[port["net"]]["net"].num_addresses
                if isinstance(host, dict):
                    if fixed_pass:
                        continue
                    low, high = _offset(host["min"], size), _offset(host["max"], size)
                    low, high = max(low, 1), min(high, size - 2)
                    free = [o for o in range(low, high + 1) if o not in networks[port["net"]]["taken"]]
                    if not free:
                        raise MapError(f"{where}: no free address from host {host['min']} to {host['max']} "
                                       f"in {networks[port['net']]['net']}")
                    picked[(dev["id"], index)] = take(port["net"], rng.choice(free), where)
                elif fixed_pass:
                    number = int(fill(host, values)) if isinstance(host, str) else host
                    picked[(dev["id"], index)] = take(port["net"], _offset(number, size), where)

    devices: list[Device] = []
    for dev in settings["devices"]:
        ports = [Port(net=p["net"], ip=picked[(dev["id"], i)], prefix=networks[p["net"]]["net"].prefixlen,
                      hidden=p.get("hide", False)) for i, p in enumerate(dev.get("ports", []))]
        at = (dev["at"][0], dev["at"][1])
        devices.append(Device(id=dev["id"], kind=dev["kind"], name=fill(dev["name"], values), at=at,
                              zone=dev.get("zone") or zone_at(zones, at), ports=ports, you=dev.get("you", False)))
    facts = _facts(settings, values, networks, devices, zones)
    return Made(values=values, networks={k: {"name": v["name"], "cidr": str(v["net"])} for k, v in networks.items()},
                devices=devices, facts=facts)


# ------------------------------------------------------------ facts

def _gateway(dev: Device, spec: dict, devices: dict[str, Device]) -> Device | None:
    """The device's default gateway: named in the map, or the one router or
    firewall on the device's first network."""
    if spec.get("gateway"):
        return devices[spec["gateway"]]
    if not dev.ports or dev.kind in ROUTING_KINDS:
        return None
    net = dev.ports[0].net
    found = [d for d in devices.values() if d.kind in ROUTING_KINDS and d.id != dev.id
             and any(p.net == net for p in d.ports)]
    return found[0] if len(found) == 1 else None


def _port_on(dev: Device, net: str) -> Port | None:
    return next((p for p in dev.ports if p.net == net), None)


def _net_facts(facts: dict[str, Fact], key: str, net: ipaddress.IPv4Network, name: str) -> None:
    facts[f"{key}.name"] = Fact(name, "text")
    facts[f"{key}.cidr"] = Fact(str(net), "cidr")
    facts[f"{key}.network"] = Fact(str(net.network_address), "ip")
    facts[f"{key}.mask"] = Fact(str(net.netmask), "ip")
    facts[f"{key}.prefix"] = Fact(str(net.prefixlen), "number")
    facts[f"{key}.broadcast"] = Fact(str(net.broadcast_address), "ip")
    facts[f"{key}.first"] = Fact(str(net.network_address + 1), "ip")
    facts[f"{key}.last"] = Fact(str(net.broadcast_address - 1), "ip")
    facts[f"{key}.hosts"] = Fact(str(net.num_addresses - 2), "number")


def _facts(settings: dict, values: dict[str, str], networks: dict[str, dict], devices: list[Device],
           zones: list[dict]) -> dict[str, Fact]:
    facts: dict[str, Fact] = {}
    for name, value in values.items():
        facts[name] = Fact(value, "number" if value.isdigit() else "text")
    zone_names = tuple(z["name"] for z in zones)
    for net_id, entry in networks.items():
        _net_facts(facts, net_id, entry["net"], entry["name"])
    by_id = {d.id: d for d in devices}
    specs = {d["id"]: d for d in settings["devices"]}
    for dev in devices:
        facts[f"{dev.id}.name"] = Fact(dev.name, "text")
        facts[f"{dev.id}.device"] = Fact(dev.id, "device", dev.name)
        if dev.zone:
            zone_name = next(z["name"] for z in zones if z["id"] == dev.zone)
            facts[f"{dev.id}.zone"] = Fact(zone_name, "text", choices=zone_names)
        for port in dev.ports:
            facts[f"{dev.id}.{port.net}.ip"] = Fact(port.ip, "ip")
        if not dev.ports:
            continue
        first = dev.ports[0]
        net = networks[first.net]["net"]
        facts[f"{dev.id}.ip"] = Fact(first.ip, "ip")
        facts[f"{dev.id}.cidr"] = Fact(f"{first.ip}/{first.prefix}", "cidr")
        facts[f"{dev.id}.net"] = Fact(str(net), "cidr")
        facts[f"{dev.id}.network"] = Fact(str(net.network_address), "ip")
        facts[f"{dev.id}.mask"] = Fact(str(net.netmask), "ip")
        facts[f"{dev.id}.prefix"] = Fact(str(net.prefixlen), "number")
        facts[f"{dev.id}.broadcast"] = Fact(str(net.broadcast_address), "ip")
        facts[f"{dev.id}.hosts"] = Fact(str(net.num_addresses - 2), "number")
        gateway = _gateway(dev, specs[dev.id], by_id)
        if gateway is not None:
            port = _port_on(gateway, first.net)
            if port is not None:
                facts[f"{dev.id}.gateway"] = Fact(port.ip, "ip")
            facts[f"{dev.id}.gateway_device"] = Fact(gateway.id, "device", gateway.name)
        dns_id = specs[dev.id].get("dns")
        if dns_id:
            dns = by_id[dns_id]
            # Its address on this device's network if it has one there (a home
            # router answering DNS), else its first address.
            port = _port_on(dns, first.net) or (dns.ports[0] if dns.ports else None)
            if port is not None:
                facts[f"{dev.id}.dns"] = Fact(port.ip, "ip")
            facts[f"{dev.id}.dns_device"] = Fact(dns.id, "device", dns.name)
    # The device marked "you" can also be asked about as you.ip, you.gateway ...
    you = next((d for d in devices if d.you), None)
    if you is not None:
        for name, fact in list(facts.items()):
            if name.startswith(f"{you.id}."):
                facts["you." + name[len(you.id) + 1:]] = fact
    return facts


def labels(made: Made, show_prefix: bool) -> dict[str, list[str]]:
    """What the map prints under each device: its addresses, except hidden ports."""
    out: dict[str, list[str]] = {}
    for dev in made.devices:
        shown = [p for p in dev.ports if not p.hidden]
        lines = []
        for port in shown:
            text = f"{port.ip}/{port.prefix}" if show_prefix else port.ip
            lines.append(text)
        out[dev.id] = lines
    return out
