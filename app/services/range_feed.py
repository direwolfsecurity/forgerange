# app/services/range_feed.py
#
# The Range inventory is the one device list. This sends it to the config
# backup server (oxidized-api, range repo: assets/white/oxidized), which
# writes Oxidized's router.db and rangeplay's teams.csv from it:
#
#   PUT /v1/inventory  {"devices": [...], "teams": [...], "for": "<user>"}
#
# It goes out on its own a few seconds after any change to the inventory or
# to a team's equipment (several changes in a row go out once), and with the
# "Send now" button. The token needs the "control" scope.
#
# Which devices: those with an Oxidized name, model and management address
# whose status says they exist (building, built, verified). A planned,
# not-deployed or retired device is left out, so Oxidized stops trying it.
# Never a password: the device logins stay on the backup server.

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.services.team_equipment import seat_of

SENT_STATUSES = ("building", "built", "verified")
DELAY_SECONDS = 3.0

_lock = threading.Lock()
_timer: Optional[threading.Timer] = None
LAST_SEND: dict = {}


def configured() -> bool:
    return bool(settings.OXIDIZED_URL and settings.OXIDIZED_TOKEN)


def _natural(name: str) -> list:
    import re
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def oxidized_devices(db: Session) -> tuple[list[dict], list[dict]]:
    """(devices to send, devices left out and why)."""
    send: list[dict] = []
    left_out: list[dict] = []
    assets = db.query(RangeAsset).filter(RangeAsset.oxidized_name.isnot(None)).all()
    for a in sorted(assets, key=lambda x: _natural(x.oxidized_name or x.name)):
        if not (a.oxidized_name or "").strip():
            continue
        why = None
        if a.status not in SENT_STATUSES:
            why = f"status is {a.status}"
        elif not a.oxidized_model:
            why = "no Oxidized model (ios, asa, ...)"
        elif a.mgmt_address is None:
            why = "no management address"
        if why:
            left_out.append({"name": a.name, "oxidized_name": a.oxidized_name, "why": why})
            continue
        send.append({
            "name": a.oxidized_name.strip(),
            "address": str(a.mgmt_address),
            "model": a.oxidized_model,
            "group": a.oxidized_group or "default",
            "port": a.ssh_port or 22,
        })
    # Two devices with one Oxidized name: the backup server would refuse the
    # whole list, so keep the first and say so.
    seen: set[str] = set()
    unique: list[dict] = []
    for d in send:
        if d["name"] in seen:
            left_out.append({"name": d["name"], "oxidized_name": d["name"], "why": "another device has this Oxidized name"})
            continue
        seen.add(d["name"])
        unique.append(d)
    return unique, left_out


def team_rows(db: Session) -> list[dict]:
    """rangeplay's team,seat rows, from every team's equipment. One backup
    server serves the whole range, so every organization's teams are sent."""
    rows = (
        db.query(Team.name, RangeAsset)
        .join(TeamAsset, TeamAsset.team_id == Team.id)
        .join(RangeAsset, RangeAsset.id == TeamAsset.asset_id)
        .all()
    )
    out: set[tuple[str, int]] = set()
    for team_name, asset in rows:
        seat = seat_of(asset)
        if seat is not None and 1 <= seat <= 999:
            out.add((team_name.replace(",", " ").replace("\n", " ").strip()[:80], seat))
    return [{"team": t, "seat": s} for t, s in sorted(out, key=lambda r: (r[0].lower(), r[1]))]


def build_feed(db: Session) -> dict:
    devices, left_out = oxidized_devices(db)
    return {"devices": devices, "teams": team_rows(db), "left_out": left_out}


def _headers() -> dict:
    return {"Authorization": "Bearer " + (settings.OXIDIZED_TOKEN or "")}


def _url(path: str) -> str:
    return (settings.OXIDIZED_URL or "").rstrip("/") + path


def explain(reply: httpx.Response) -> str:
    """A plain sentence for an answer that is not OK."""
    if reply.status_code == 401:
        return "the backup server refused the token (FORGERANGE_OXIDIZED_TOKEN)"
    if reply.status_code == 403:
        return ("the token's scope is too small: on the backup server run "
                "sudo bash install.sh --token forgerange control, and put the new token in ForgeRange's .env")
    if reply.status_code == 404:
        return "the backup server is too old for this: git pull and run its install.sh --go"
    try:
        detail = reply.json().get("error")
    except ValueError:
        detail = None
    return f"the backup server answered {reply.status_code}" + (f": {detail}" if detail else "")


def send_inventory(db: Session, by: str = "forgerange") -> dict:
    """Send the device and team list now. Never raises: the answer says what happened."""
    feed = build_feed(db)
    result = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "by": by,
        "devices": len(feed["devices"]),
        "teams": len(feed["teams"]),
        "ok": False,
        "id": None,
        "error": None,
    }
    if not configured():
        result["error"] = "no backup server is set (FORGERANGE_OXIDIZED_URL and _TOKEN)"
    else:
        body = {"devices": feed["devices"], "teams": feed["teams"], "for": by}
        try:
            reply = httpx.put(_url("/v1/inventory"), json=body, headers=_headers(), timeout=10)
        except httpx.HTTPError:
            result["error"] = "the backup server is not answering"
        else:
            if reply.status_code in (200, 202):
                result["ok"] = True
                try:
                    result["id"] = reply.json().get("id")
                except ValueError:
                    pass
            else:
                result["error"] = explain(reply)
    with _lock:
        LAST_SEND.clear()
        LAST_SEND.update(result)
    return result


def server_state() -> dict:
    """What the backup server says it did with the last list (GET /v1/inventory)."""
    if not configured():
        return {"configured": False, "error": None, "data": None}
    try:
        reply = httpx.get(_url("/v1/inventory"), headers=_headers(), timeout=5)
    except httpx.HTTPError:
        return {"configured": True, "error": "the backup server is not answering", "data": None}
    if reply.status_code != 200:
        return {"configured": True, "error": explain(reply), "data": None}
    try:
        return {"configured": True, "error": None, "data": reply.json()}
    except ValueError:
        return {"configured": True, "error": "the backup server sent something that is not JSON", "data": None}


def last_send() -> dict:
    with _lock:
        return dict(LAST_SEND)


def _default_session_factory():
    from app.db import SessionLocal
    return SessionLocal()


def send_soon(by: str = "forgerange", session_factory: Optional[Callable] = None) -> None:
    """Send the list a few seconds from now, once, however many changes come
    in the meantime. Does nothing when no backup server is set."""
    global _timer
    if not configured():
        return
    factory = session_factory or _default_session_factory

    def go() -> None:
        global _timer
        with _lock:
            _timer = None
        try:
            with factory() as db:
                send_inventory(db, by)
        except Exception as e:  # noqa: BLE001 - a background send must never crash anything
            with _lock:
                LAST_SEND.clear()
                LAST_SEND.update({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": by,
                                  "ok": False, "error": f"{e.__class__.__name__}: {str(e)[:200]}"})

    with _lock:
        if _timer is not None:
            _timer.cancel()
        _timer = threading.Timer(DELAY_SECONDS, go)
        _timer.daemon = True
        _timer.start()


def cancel_pending() -> None:
    """For tests: forget a send that has not gone out yet."""
    global _timer
    with _lock:
        if _timer is not None:
            _timer.cancel()
            _timer = None
