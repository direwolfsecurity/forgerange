# app/services/team_live.py
#
# Live status for ONE team's devices and services, for the team pages
# (players see it too). Read-only: a ping or TCP connect to each device's
# management address (app/services/range_status.probe), and a TCP connect
# to each TCP service's address and port. Nothing logs in, nothing is sent.
#
# Each answer is kept for CACHE_SECONDS per address, so many players
# opening the page at once still check each address once a minute.

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.services import range_status

CACHE_SECONDS = 60

_lock = threading.Lock()
# (address, port or None) -> (when checked, {"reach", "how"})
_cache: dict[tuple, tuple[float, dict]] = {}


def _check_one(target: tuple) -> dict:
    address, port = target
    if port is None:
        r = range_status.probe(address)
        return {"reach": r["reach"], "how": r["how"]}
    ms = range_status.tcp_connect(address, port)
    if ms is None:
        return {"reach": "down", "how": None}
    return {"reach": "up", "how": f"tcp/{port}"}


def _answers(targets: set[tuple]) -> dict[tuple, dict]:
    """The answer for each target, checking only those not seen lately."""
    now = time.monotonic()
    with _lock:
        known = {t: v for t, (at, v) in _cache.items() if t in targets and now - at < CACHE_SECONDS}
    todo = [t for t in targets if t not in known]
    if todo:
        with ThreadPoolExecutor(max_workers=min(32, len(todo))) as pool:
            fresh = dict(zip(todo, pool.map(_check_one, todo)))
        with _lock:
            for t, v in fresh.items():
                _cache[t] = (time.monotonic(), v)
        known.update(fresh)
    return known


def team_live(devices: list[dict], services: list[dict]) -> dict:
    """devices: [{"id", "status", "mgmt_address"}]
    services: [{"id", "address", "port", "proto", "device_status"}]"""
    targets: set[tuple] = set()
    for d in devices:
        if d["mgmt_address"] and d["status"] not in range_status.SKIP_STATUSES:
            targets.add((d["mgmt_address"], None))
    for s in services:
        if s["proto"] == "tcp" and s["device_status"] not in range_status.SKIP_STATUSES:
            targets.add((s["address"], s["port"]))
    answers = _answers(targets)

    out_devices = {}
    for d in devices:
        if not d["mgmt_address"]:
            out_devices[d["id"]] = {"reach": "no_address", "how": None}
        elif d["status"] in range_status.SKIP_STATUSES:
            out_devices[d["id"]] = {"reach": "not_checked", "how": None}
        else:
            out_devices[d["id"]] = answers[(d["mgmt_address"], None)]
    out_services = {}
    for s in services:
        if s["proto"] != "tcp" or s["device_status"] in range_status.SKIP_STATUSES:
            out_services[s["id"]] = {"reach": "not_checked", "how": None}
        else:
            out_services[s["id"]] = answers[(s["address"], s["port"])]
    return {
        "checked_at": datetime.now(timezone.utc),
        "devices": out_devices,
        "services": out_services,
    }


def clear_cache() -> None:
    with _lock:
        _cache.clear()
