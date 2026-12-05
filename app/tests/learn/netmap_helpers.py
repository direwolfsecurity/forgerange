"""Network map packs for the tests (pack type netmap)."""

import copy
import io
import json
import zipfile

from .helpers import pack_meta

ZONES = [
    {"id": "outside", "name": "Outside", "area": [0, 0, 3, 8]},
    {"id": "edge", "name": "Edge", "area": [3, 0, 2, 8]},
    {"id": "dmz", "name": "DMZ", "area": [5, 0, 7, 3]},
    {"id": "inside", "name": "Inside", "area": [5, 3, 7, 5]},
]

READ_MAP = {
    "mode": "read",
    "intro": "You are the PC with the ring.",
    "values": {"team": {"min": 101, "max": 114}, "size": {"pick": [24, 25, 26]}},
    "zones": ZONES,
    "networks": [
        {"id": "classroom", "name": "Classroom", "cidr": "192.168.31.0/24"},
        {"id": "dmz-net", "name": "DMZ", "cidr": "172.16.{team}.0/24"},
        {"id": "inside-net", "name": "Inside", "cidr": "192.168.{team}.0/{size}"},
    ],
    "devices": [
        {"id": "internet", "kind": "internet", "name": "Internet", "at": [1, 1]},
        {"id": "edge-1", "kind": "router", "name": "EDGE-1", "at": [1, 4], "ports": [{"net": "classroom", "host": 1}]},
        {"id": "fw", "kind": "firewall", "name": "FW-{team}", "at": [4, 4],
         "ports": [{"net": "classroom", "host": "{team}"}, {"net": "dmz-net", "host": 1},
                   {"net": "inside-net", "host": 1}]},
        {"id": "sw-in", "kind": "switch", "name": "SW-IN", "at": [8, 5]},
        {"id": "web", "kind": "server", "name": "WEB-1", "at": [10, 1],
         "ports": [{"net": "dmz-net", "host": {"min": 10, "max": 200}}]},
        {"id": "dns", "kind": "server", "name": "DNS-1", "at": [11, 4],
         "ports": [{"net": "inside-net", "host": {"min": 2, "max": -2}}]},
        {"id": "pc1", "kind": "pc", "name": "PC-1", "at": [6, 7], "dns": "dns",
         "ports": [{"net": "inside-net", "host": {"min": 2, "max": -2}}]},
        {"id": "pc2", "kind": "pc", "name": "PC-2", "at": [8, 7], "you": True, "dns": "dns",
         "ports": [{"net": "inside-net", "host": {"min": 2, "max": -2}}]},
    ],
    "links": [["internet", "edge-1"], ["edge-1", "fw"], ["fw", "web"], ["fw", "sw-in"], ["sw-in", "dns"],
              ["sw-in", "pc1"], ["sw-in", "pc2"]],
    "show_prefix": True,
    "questions": [
        {"id": "gateway", "ask": "You are {you.name}. What is your default gateway?", "answer": "you.gateway",
         "hint": "Follow your cable past the switch.", "explain": "{fw.name} has {you.gateway} on your network."},
        {"id": "click-gateway", "ask": "Click your default gateway.", "answer": "you.gateway_device",
         "explain": "{you.gateway_device} owns {you.gateway}."},
        {"id": "mask", "ask": "What mask is /{you.prefix}?", "answer": "you.mask", "points": 2,
         "explain": "{you.mask}."},
        {"id": "web-zone", "ask": "Which zone is {web.name} in?", "answer": "web.zone", "explain": "The {web.zone}."},
    ],
}

BUILD_MAP = {
    "mode": "build",
    "zones": ZONES,
    "fixed": [{"id": "internet", "kind": "internet", "name": "Internet", "at": [1, 1]}],
    "parts": [
        {"id": "router", "kind": "router", "name": "Router"},
        {"id": "firewall", "kind": "firewall", "name": "Firewall"},
        {"id": "switch-a", "kind": "switch", "name": "Switch A"},
        {"id": "web", "kind": "server", "name": "Web server"},
        {"id": "pc1", "kind": "pc", "name": "PC-1"},
    ],
    "goals": [
        {"id": "edge", "text": "The router connects the Internet to the firewall.",
         "rule": {"all": [{"linked": ["internet", "router"]}, {"linked": ["router", "firewall"]}]},
         "hint": "One cable each."},
        {"id": "web-dmz", "text": "The web server is in the DMZ.",
         "rule": {"in_zone": {"devices": ["web"], "zone": "dmz"}}, "hint": "Top right."},
        {"id": "pc-switch", "text": "PC-1 plugs into a switch.",
         "rule": {"plugs_into": {"devices": ["pc1"], "kind": "switch"}}},
        {"id": "through-fw", "text": "PC-1 reaches the web server only through the firewall.",
         "rule": {"only_through": {"from": "pc1", "to": "web", "via": "firewall"}}},
    ],
    "checks": 3,
    "solution": {
        "at": {"router": [4, 1], "firewall": [4, 4], "switch-a": [8, 5], "web": [10, 1], "pc1": [8, 7]},
        "links": [["internet", "router"], ["router", "firewall"], ["firewall", "web"], ["firewall", "switch-a"],
                  ["switch-a", "pc1"]],
    },
    "explain": "The firewall sits between every zone.",
}


def read_map(**extra):
    doc = copy.deepcopy(READ_MAP)
    doc.update(extra)
    return doc


def build_map(**extra):
    doc = copy.deepcopy(BUILD_MAP)
    doc.update(extra)
    return doc


def netmap_meta(key="test-map", version="1.0.0", **extra):
    meta = pack_meta(key, version, **extra)
    meta["type"] = "netmap"
    meta["title"] = "Test map"
    return meta


def netmap_zip(packs: dict[str, tuple[dict, dict]], prefix="learn-main/") -> bytes:
    """packs: folder -> (pack.json, map.json), in packs/netmap/<folder>/."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, (meta, doc) in packs.items():
            archive.writestr(f"{prefix}packs/netmap/{folder}/pack.json", json.dumps(meta))
            archive.writestr(f"{prefix}packs/netmap/{folder}/map.json", json.dumps(doc))
    return buffer.getvalue()
