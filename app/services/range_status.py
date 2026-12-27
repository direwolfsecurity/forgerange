# app/services/range_status.py
#
# Live status for the range inventory, read-only:
#   1. Does each device answer? A ping, or if ping is blocked, a TCP
#      connect to a management port (SSH, HTTPS, Proxmox 8006, HTTP).
#      Nothing logs in and nothing is sent beyond the connect.
#   2. Is it backed up? Oxidized's /v1/status (range repo,
#      assets/white/oxidized/docs/api.md), matched by oxidized_name.
#
# The browser never talks to the devices or to Oxidized: the backend checks
# and keeps the answer for CACHE_SECONDS. A tool that is down shows as
# "unknown"; it never breaks the inventory page.

from __future__ import annotations

import os
import socket
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from app.config import settings

CACHE_SECONDS = 60
PING_TIMEOUT = 1.0
TCP_TIMEOUT = 0.6
TCP_PORTS = (22, 443, 8006, 80)
# Devices in these states are switched off on purpose, so they are not
# checked. Planned ones are: an answer means it is built and the status
# in the inventory can be moved on.
SKIP_STATUSES = {"not_deployed", "retired"}

_lock = threading.Lock()
_cache: dict = {"at": 0.0, "key": None, "value": None}


# ------------------------------------------------------------ answering?

def _checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    total = (total >> 16) + (total & 0xFFFF)
    total += total >> 16
    return ~total & 0xFFFF


def ping(address: str, timeout: float = PING_TIMEOUT) -> Optional[float]:
    """One ICMP echo with an unprivileged ping socket (IPv4).

    Returns milliseconds, None for no answer. Raises PermissionError when
    the system does not allow ping sockets (then TCP is used instead)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP)
    try:
        sock.settimeout(timeout)
        payload = os.urandom(8)
        header = struct.pack("!BBHHH", 8, 0, 0, 0, 1)
        packet = struct.pack("!BBHHH", 8, 0, _checksum(header + payload), 0, 1) + payload
        start = time.monotonic()
        sock.sendto(packet, (address, 0))
        deadline = start + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            sock.settimeout(left)
            try:
                reply, _ = sock.recvfrom(1024)
            except socket.timeout:
                return None
            # Echo reply (type 0) carrying our payload.
            if reply[:1] == b"\0" and reply[8:16] == payload:
                return (time.monotonic() - start) * 1000
    except OSError as err:
        if isinstance(err, PermissionError):
            raise
        return None
    finally:
        sock.close()


def tcp_connect(address: str, port: int, timeout: float = TCP_TIMEOUT) -> Optional[float]:
    """Milliseconds to open (and close) a TCP connection, None if it fails.

    A "connection refused" also proves the device is there."""
    start = time.monotonic()
    try:
        with socket.create_connection((address, port), timeout=timeout):
            pass
    except ConnectionRefusedError:
        return (time.monotonic() - start) * 1000
    except OSError:
        return None
    return (time.monotonic() - start) * 1000


def probe(address: str) -> dict:
    """{"reach": "up"|"down", "how": "ping"|"tcp/22"|..., "ms": float|None}"""
    try:
        ms = ping(address)
        if ms is not None:
            return {"reach": "up", "how": "ping", "ms": round(ms, 1)}
    except PermissionError:
        pass
    for port in TCP_PORTS:
        ms = tcp_connect(address, port)
        if ms is not None:
            return {"reach": "up", "how": f"tcp/{port}", "ms": round(ms, 1)}
    return {"reach": "down", "how": None, "ms": None}


# ------------------------------------------------------------ backed up?

def _refused_why(reply) -> str:
    """A 403 from the backup server: a token with too small a scope (JSON from its API),
    or this server's address is not on its allow list (plain text or HTML from its nginx)."""
    try:
        body = reply.json()
    except ValueError:
        body = None
    detail = body.get("error") if isinstance(body, dict) else None
    if detail:
        return f"the backup server refused the request: {detail}"
    return ("the backup server does not let this address in (403). It only allows WHITECELL: "
            "set FORGERANGE_OXIDIZED_URL to its WHITECELL address, http://172.16.12.50")


def oxidized_status() -> dict:
    """Oxidized's /v1/status, or why it could not be read."""
    url = (settings.OXIDIZED_URL or "").rstrip("/")
    token = settings.OXIDIZED_TOKEN or ""
    if not url or not token:
        return {"configured": False, "error": None, "data": None}
    try:
        reply = httpx.get(
            url + "/v1/status",
            headers={"Authorization": "Bearer " + token},
            timeout=5,
        )
    except httpx.HTTPError:
        return {"configured": True, "error": "the backup server is not answering", "data": None}
    if reply.status_code == 401:
        return {"configured": True, "error": "the backup server refused the token", "data": None}
    if reply.status_code == 403:
        return {"configured": True, "error": _refused_why(reply), "data": None}
    if reply.status_code != 200:
        return {"configured": True, "error": f"the backup server answered {reply.status_code}", "data": None}
    try:
        return {"configured": True, "error": None, "data": reply.json()}
    except ValueError:
        return {"configured": True, "error": "the backup server sent something that is not JSON", "data": None}


# ------------------------------------------------------------ together

def _check(assets: list[dict], server_states: Optional[Callable[[], dict]] = None) -> dict:
    """assets: [{"id", "name", "status", "mgmt_address", "oxidized_name",
    "by_checker"}]. Devices with by_checker are never pinged: their state
    comes from server_states() ({asset id: {"reach", ...}})."""
    checked = {}
    if server_states is not None and any(a.get("by_checker") for a in assets):
        checked = server_states()
    to_probe = [
        a for a in assets
        if a["mgmt_address"] and a["status"] not in SKIP_STATUSES and not a.get("by_checker")
    ]
    results: dict[str, dict] = {}
    if to_probe:
        with ThreadPoolExecutor(max_workers=min(64, len(to_probe))) as pool:
            for a, r in zip(to_probe, pool.map(lambda x: probe(x["mgmt_address"]), to_probe)):
                results[a["id"]] = r

    ox = oxidized_status()
    nodes: dict[str, dict] = {}
    late: set[str] = set()
    if ox["data"]:
        for node in ox["data"].get("nodes") or []:
            for key in (node.get("name"), node.get("full_name")):
                if key:
                    nodes[key] = node
        late = set(ox["data"].get("late") or [])

    out_assets: dict[str, dict] = {}
    for a in assets:
        if not a["mgmt_address"]:
            reach = {"reach": "no_address", "how": None, "ms": None}
        elif a["status"] in SKIP_STATUSES:
            reach = {"reach": "not_checked", "how": None, "ms": None}
        elif a.get("by_checker"):
            found = checked.get(a["id"]) or {"reach": "not_checked"}
            reach = {"reach": found["reach"], "how": "service checker", "ms": None}
        else:
            reach = results[a["id"]]
        backup = None
        name = a["oxidized_name"]
        if name and ox["data"] is not None:
            node = nodes.get(name)
            if node is None:
                backup = {"status": "not_in_oxidized", "last_end": None, "late": False}
            else:
                backup = {
                    "status": node.get("status") or "never",
                    "last_end": node.get("last_end"),
                    "late": node.get("name") in late or node.get("full_name") in late,
                }
        out_assets[a["id"]] = {**reach, "backup": backup}

    data = ox["data"] or {}
    return {
        "checked_at": datetime.now(timezone.utc),
        "oxidized": {
            "configured": ox["configured"],
            "error": ox["error"],
            "healthy": data.get("healthy") if ox["data"] is not None else None,
            "devices": data.get("devices"),
            "ok": data.get("ok"),
            "failing": data.get("failing") or [],
            "late": data.get("late") or [],
        },
        "assets": out_assets,
    }


def range_status(assets: list[dict], refresh: bool = False,
                 server_states: Optional[Callable[[], dict]] = None) -> dict:
    """The cached status, checked again when older than CACHE_SECONDS, when
    the device list changed, or when refresh is asked for. One check at a
    time: a second caller waits for the first and gets its answer."""
    key = tuple(sorted((a["id"], a["status"], a["mgmt_address"] or "", a["oxidized_name"] or "",
                        bool(a.get("by_checker"))) for a in assets))
    with _lock:
        fresh = time.monotonic() - _cache["at"] < CACHE_SECONDS
        if not refresh and fresh and _cache["key"] == key and _cache["value"] is not None:
            return _cache["value"]
        value = _check(assets, server_states)
        _cache.update(at=time.monotonic(), key=key, value=value)
        return value


def clear_cache() -> None:
    with _lock:
        _cache.update(at=0.0, key=None, value=None)
