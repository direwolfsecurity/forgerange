"""A made-up learn repo zip, for the tests only."""

import io
import json
import zipfile
from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, User
from app.models.enums import RoleType

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, role=RoleType.player, org=None):
    user = User(
        username=f"u{uuid4().hex[:10]}",
        password_hash=hash_password("pw-not-used-12"),
        role=role,
        platform_roles=[role.value],
        org_id=org.id if org else None,
    )
    db.add(user)
    db.flush()
    return user


def pack_meta(key="test-ports", version="1.0.0", **extra):
    meta = {
        "schema": 1, "id": key, "type": "flashcards", "title": "Test ports", "summary": "For tests.",
        "version": version, "level": "intro", "minutes": 5, "frameworks": ["attack:T1046"],
    }
    meta.update(extra)
    return meta


def cards(n=3, image=False):
    out = [{"id": f"c{i}", "front": f"Q{i}?", "back": f"A{i}."} for i in range(1, n + 1)]
    if image:
        out[0]["image"] = "images/net.png"
        out[0]["image_alt"] = "A network"
    return {"cards": out}


def repo_zip(packs: dict[str, tuple[dict, dict]], prefix="learn-v0.1.0/", extra: dict | None = None,
             kind_folder: str | None = "flashcards") -> bytes:
    """packs: folder -> (pack.json, cards.json), in packs/<kind_folder>/<folder>/.
    kind_folder=None makes the old flat layout (packs/<folder>/) of early releases."""
    where = f"packs/{kind_folder}" if kind_folder else "packs"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}README.md", "readme")
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, (meta, items) in packs.items():
            archive.writestr(f"{prefix}{where}/{folder}/pack.json", json.dumps(meta))
            archive.writestr(f"{prefix}{where}/{folder}/cards.json", json.dumps(items))
        for name, data in (extra or {}).items():
            archive.writestr(prefix + name, data)
    return buffer.getvalue()


def pcap_meta(key="test-arp", version="1.0.0", **extra):
    meta = pack_meta(key, version, **extra)
    meta["type"] = "pcap"
    meta["title"] = "Test ARP"
    return meta


def arp_exercise(**extra):
    doc = {
        "scenario": "arp",
        "options": {"noise_pairs": {"min": 1, "max": 3}},
        "intro": "Open the capture in Wireshark.",
        "questions": [
            {"id": "who-answered", "ask": "Which MAC address answered the request for {target_ip}?",
             "answer": "target_mac", "hint": "Replies have opcode 2.",
             "explain": "Frame {reply_frame} says {target_ip} is at {target_mac}.", "points": 2},
            {"id": "how-many", "ask": "How many frames are in the capture?", "answer": "frame_count",
             "explain": "There are {frame_count} frames."},
            {"id": "vendor", "ask": "Who made the network card at {target_ip}?", "answer": "target_vendor",
             "explain": "Wireshark names the maker from the first half of the MAC address."},
        ],
    }
    doc.update(extra)
    return doc


def pcap_zip(packs: dict[str, tuple[dict, dict]], prefix="learn-main/") -> bytes:
    """packs: folder -> (pack.json, exercise.json)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, (meta, doc) in packs.items():
            archive.writestr(f"{prefix}packs/pcap/{folder}/pack.json", json.dumps(meta))
            archive.writestr(f"{prefix}packs/pcap/{folder}/exercise.json", json.dumps(doc))
    return buffer.getvalue()


def every_block_traffic():
    """A recipe that uses every block (see services/learn/pcap/recipe.py)."""
    return {
        "hosts": {
            "pc": {"os": "windows", "vendor": "Dell", "name": "ws-101"},
            "srv": {"vendor": "VMware", "os": "linux", "name": "intranet.northwind.example"},
            "web": {"internet": True, "name": "shop.gadgets.example"},
        },
        "values": {"user": {"words": "usernames"}, "pass": {"words": "passwords"},
                   "auth": {"base64": "{user}:{pass}"}},
        "steps": [
            {"do": "dhcp", "name": "boot", "client": "pc"},
            {"do": "arp", "name": "gw", "from": "pc", "to": "gateway"},
            {"do": "dns", "name": "lookup", "from": "pc", "query": "{web.name}"},
            {"do": "ping", "name": "ping", "from": "pc", "to": "web", "count": 2},
            {"do": "traceroute", "name": "trace", "from": "pc", "to": "web", "probes": 1},
            {"do": "http", "name": "login", "from": "pc", "to": "srv", "method": "POST", "path": "/login",
             "headers": {"Content-Type": "application/x-www-form-urlencoded", "Authorization": "Basic {auth}"},
             "body": "user={user}&pass={pass}", "status": 302,
             "response_headers": {"Location": "/home", "Set-Cookie": "sid=abc123"}},
            {"do": "tcp", "name": "ftp", "from": "pc", "to": "srv", "port": 21, "protocol": "FTP", "messages": [
                {"from": "server", "data": "220 Welcome\r\n", "marks": {"ftp.response.code": "220"}},
                {"from": "client", "data": "USER {user}\r\n", "name": "user",
                 "marks": {"ftp.request.command": "USER", "ftp.request.arg": "{user}"}},
                {"from": "server", "data": "331 Password required\r\n"},
                {"from": "client", "data": "PASS {pass}\r\n", "name": "pass", "marks": {"ftp.request.arg": "{pass}"}},
                {"from": "server", "data": "230 Logged in\r\n", "name": "ok"},
            ]},
            {"do": "tcp", "name": "scan", "from": "pc", "to": "srv", "port": "{n}", "open": "refused",
             "repeat": 3, "gap_ms": 1},
            {"do": "tcp", "name": "quiet", "from": "pc", "to": "web", "port": 8080, "open": "filtered"},
            {"do": "tls", "name": "tls", "from": "pc", "to": "web"},
            {"do": "udp", "name": "syslog", "from": "srv", "to": "gateway", "port": 514, "protocol": "Syslog",
             "messages": [{"from": "client", "data": "<13>backup done"}]},
            {"do": "noise", "count": 8},
        ],
        "facts": {
            "user": {"value": "{user}", "frame": "ftp.user", "field": "ftp.request.arg"},
            "pass": {"value": "{pass}", "frame": "login.request", "field": "urlencoded-form.value"},
            "auth_pass": {"value": "{pass}", "frame": "login.request", "field": "http.authorization"},
            "web_ip": {"kind": "ip", "frame": "lookup.response", "field": "dns.a"},
            "pc_mac": {"kind": "mac", "frame": "boot.discover", "field": "dhcp.hw.mac_addr"},
            "login_frame": {"frame_number": "login.request"},
            "syn_count": {"count": {"label": "syn"}},
            "dns_count": {"count": {"protocol": "DNS"}},
            "scan_count": {"count": {"step": "scan", "label": "rst"}},
            "hop2": {"kind": "ip", "frame": "trace.hop2-1", "field": "ip.src"},
            "sni": {"frame": "tls.client-hello", "field": "tls.handshake.extensions_server_name"},
            "server": {"frame": "login.response", "field": "http.server"},
        },
    }


def http_login_exercise(**extra):
    doc = {
        "intro": "Someone logged in to the intranet over plain HTTP.",
        "traffic": {
            "hosts": {"pc": {"os": "windows"}, "web": {"os": "linux", "name": "intranet.northwind.example"}},
            "values": {"user": {"words": "usernames"}, "pass": {"words": "passwords"}},
            "steps": [
                {"do": "dns", "name": "lookup", "from": "pc", "query": "{web.name}"},
                {"do": "http", "name": "login", "from": "pc", "to": "web", "method": "POST", "path": "/login",
                 "headers": {"Content-Type": "application/x-www-form-urlencoded"},
                 "body": "user={user}&pass={pass}", "status": 302, "response_headers": {"Location": "/home"}},
                {"do": "noise", "count": [3, 6]},
            ],
            "facts": {
                "web_ip": {"kind": "ip", "frame": "lookup.response", "field": "dns.a", "filter": "dns"},
                "password": {"value": "{pass}", "frame": "login.request", "field": "urlencoded-form.value",
                             "filter": "http.request.method == \"POST\""},
                "login_frame": {"frame_number": "login.request"},
            },
        },
        "questions": [
            {"id": "password", "ask": "What password was sent to the intranet server?", "answer": "password",
             "hint": "Look for an HTTP POST.", "explain": "Frame {login_frame} sends it in the form: {password}."},
            {"id": "server-ip", "ask": "What IP address did the DNS server give for the intranet?",
             "answer": "web_ip", "explain": "The DNS response says {web_ip}."},
        ],
    }
    doc.update(extra)
    return doc


def packets_meta(key="test-handshake", version="1.0.0", **extra):
    meta = pack_meta(key, version, **extra)
    meta["type"] = "packets"
    meta["title"] = "Test handshake"
    return meta


def handshake_builder(**extra):
    """A packet builder: answer a SYN, then answer a ping with the layers to pick."""
    doc = {
        "intro": "Build the reply to each packet.",
        "hosts": {"pc": {"os": "windows", "name": ["laptop-7", "lab-pc"]},
                  "web": {"os": "linux", "name": "intranet"},
                  "far": {"internet": True, "os": "linux", "hops": 6}},
        "values": {"eph": {"number": [49152, 65535]}, "cseq": {"number": [1000, 4294967295]},
                   "sseq": {"number": [1000, 4000000000]}, "port": {"pick": [80, 443]},
                   "pid": {"number": [1, 65535]}, "pseq": {"number": [1, 200]}},
        "puzzles": [
            {"id": "syn-ack", "title": "Answer the SYN", "points": 2,
             "ask": "{pc.name} wants a web page from {web.name}. Build the reply.",
             "hint": "A reply goes back the way the request came.",
             "explain": "Swap the addresses and ports. Ack = {cseq} + 1.",
             "given": [{"from": "pc", "to": "web", "layers": ["eth", "ip", "tcp"],
                        "fields": {"tcp.sport": "{eph}", "tcp.dport": "{port}", "tcp.seq": "{cseq}",
                                   "tcp.ack": "0", "tcp.flags": "SYN"}}],
             "reply": {"from": "web", "to": "pc", "layers": ["eth", "ip", "tcp"],
                       "fields": {"tcp.sport": "{port}", "tcp.dport": "{eph}", "tcp.seq": "{sseq}",
                                  "tcp.ack": "{cseq+1}", "tcp.flags": "SYN, ACK"},
                       "show": ["eth.type", "ip.proto"], "any": ["tcp.seq"],
                       "why": {"tcp.ack": "The next byte the server expects."}},
             "decoys": ["{cseq}", "{cseq+2}", "128"]},
            {"id": "pong", "title": "Answer the ping",
             "ask": "{far.ip} pings {pc.name}. Build the reply, layers too.",
             "explain": "An echo reply keeps the id and sequence number.",
             "given": [{"from": "far", "to": "pc", "layers": ["eth", "ip", "icmp"],
                        "fields": {"icmp.type": "Echo request", "icmp.code": "0",
                                   "icmp.id": "{pid}", "icmp.seq": "{pseq}"}}],
             "reply": {"from": "pc", "to": "far", "layers": ["eth", "ip", "icmp"], "build_layers": True,
                       "fields": {"icmp.type": "0", "icmp.code": "0", "icmp.id": "{pid}", "icmp.seq": "{pseq}"}}},
        ],
    }
    doc.update(extra)
    return doc


def packets_zip(packs: dict[str, tuple[dict, dict]], prefix="learn-main/") -> bytes:
    """packs: folder -> (pack.json, builder.json)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, (meta, doc) in packs.items():
            archive.writestr(f"{prefix}packs/packets/{folder}/pack.json", json.dumps(meta))
            archive.writestr(f"{prefix}packs/packets/{folder}/builder.json", json.dumps(doc))
    return buffer.getvalue()
