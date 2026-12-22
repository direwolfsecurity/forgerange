# app/services/economy.py
#
# Talks to the resource servers of a ClassCoin economy (classcoin repo,
# docs/module_api.md). ForgeRange owns the player list:
#
#   - it sends every player's handle to every resource, a few seconds after a
#     login is made, renamed or removed, and with the "Send now" button;
#   - a student links their wallet on ONE resource, and the next send copies
#     the address to all the others;
#   - "Open" asks the resource for a link that signs the student in once, so
#     no ForgeRange password ever leaves ForgeRange.
#
# Our token can manage players and rigs. It can't reset a chain. A resource
# never deletes a player because we did: that player may own coins there.

from __future__ import annotations

import re
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import fernet_decrypt, fernet_encrypt
from app.models import User
from app.models.economy import EconomyResource
from app.models.enums import RoleType

NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
URL_RE = re.compile(r"^https://[A-Za-z0-9.-]+(:[0-9]{1,5})?$")
RIG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,19}$")
ENTER_RE = re.compile(r"^/enter/[A-Za-z0-9_-]+$")
MAX_RESOURCES = 20
TIMEOUT = 6
DELAY_SECONDS = 3.0
# Opening the Economy page or a resource sends the list again if the last
# send is older than this, so a newly linked wallet reaches every resource.
STALE_AFTER = timedelta(seconds=45)

_sync_lock = threading.Lock()
_timer_lock = threading.Lock()
_timers: dict[UUID, threading.Timer] = {}


class EconomyError(Exception):
    """Something the reader should see, in plain words. status: HTTP code to answer with."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------
# The connection file (forgerange.json)
# ------------------------------------------------------------

def read_connection(data: dict) -> list[dict]:
    """Check forgerange.json and return its resources. Raises EconomyError."""
    if not isinstance(data, dict) or data.get("kind") != "classcoin-economy":
        raise EconomyError("This is not a forgerange.json from build-economy.sh.", 422)
    if data.get("version") != 1:
        raise EconomyError("This file is for another version of ForgeRange.", 422)
    ca = data.get("ca")
    try:
        ssl.create_default_context(cadata=ca if isinstance(ca, str) and ca else "none")
    except (ssl.SSLError, ValueError):
        raise EconomyError("The certificate (ca) in the file can't be read.", 422) from None
    items = data.get("resources")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_RESOURCES:
        raise EconomyError(f"The file needs 1 to {MAX_RESOURCES} resources.", 422)
    out, names = [], set()
    for item in items:
        item = item if isinstance(item, dict) else {}
        name, url = str(item.get("name", "")), str(item.get("url", ""))
        public_url, token = str(item.get("public_url") or url), str(item.get("token", ""))
        if not NAME_RE.match(name) or name in names:
            raise EconomyError("Every resource needs its own short name.", 422)
        if not URL_RE.match(url) or not URL_RE.match(public_url):
            raise EconomyError(f"{name}: the address must look like https://electricity.lab:8443", 422)
        if not token:
            raise EconomyError(f"{name}: the token is missing.", 422)
        names.add(name)
        out.append({"name": name, "url": url, "public_url": public_url, "token": token, "ca": ca})
    return out


def save_connection(db: Session, org_id: UUID, items: list[dict]) -> list[EconomyResource]:
    """The file is the whole list: resources that are not in it are forgotten here."""
    old = {r.name: r for r in resources_of(db, org_id)}
    for position, item in enumerate(items):
        row = old.pop(item["name"], None)
        if row is None:
            row = EconomyResource(org_id=org_id, name=item["name"], info={}, seen_addresses={})
            db.add(row)
        row.position = position
        row.url, row.public_url, row.ca_pem = item["url"], item["public_url"], item["ca"]
        row.token_encrypted = fernet_encrypt(item["token"])
    for row in old.values():
        db.delete(row)
    db.flush()
    return resources_of(db, org_id)


def resources_of(db: Session, org_id: UUID) -> list[EconomyResource]:
    return (
        db.query(EconomyResource)
        .filter(EconomyResource.org_id == org_id)
        .order_by(EconomyResource.position, EconomyResource.name)
        .all()
    )


# ------------------------------------------------------------
# One call to one resource
# ------------------------------------------------------------

def call(resource: EconomyResource, method: str, path: str, body: Optional[dict] = None) -> dict:
    """Raises EconomyError with a plain sentence."""
    try:
        token = fernet_decrypt(resource.token_encrypted)
    except HTTPException:
        raise EconomyError("its saved token can't be read any more: load forgerange.json again") from None
    try:
        reply = httpx.request(
            method, resource.url + path, json=body, timeout=TIMEOUT,
            verify=ssl.create_default_context(cadata=resource.ca_pem),
            headers={"Authorization": "Bearer " + token},
        )
    except httpx.ConnectError as err:
        if "CERTIFICATE_VERIFY_FAILED" in str(err):
            raise EconomyError("its certificate is not from the classroom CA in forgerange.json") from None
        raise EconomyError("it is not answering") from None
    except httpx.HTTPError:
        raise EconomyError("it is not answering") from None
    try:
        answer = reply.json()
    except ValueError:
        answer = None
    if reply.status_code == 200 and isinstance(answer, dict):
        return answer
    detail = str(answer.get("error") or answer.get("detail") or "")[:200] if isinstance(answer, dict) else ""
    if reply.status_code == 401:
        raise EconomyError("it refused the token: run build-economy.sh --go --new-tokens and load forgerange.json again")
    if reply.status_code == 403:
        raise EconomyError("it refused this server's address or token: ForgeRange must be in ADMIN_IPS "
                           f"in economy.conf ({detail or 'forbidden'})")
    raise EconomyError(detail or f"it answered {reply.status_code}",
                       404 if reply.status_code == 404 else 502)


# ------------------------------------------------------------
# Sending the player list
# ------------------------------------------------------------

def players_of(db: Session, org_id: UUID) -> tuple[dict[str, User], list[str]]:
    """({handle on the resources: player}, players left out).

    The resources use small letters only. Two logins that differ only in
    capitals would become one player there, so only one of them is sent."""
    rows = (
        db.query(User)
        .filter(User.org_id == org_id, User.role == RoleType.player)
        .order_by(User.created_at, User.username)
        .all()
    )
    players: dict[str, User] = {}
    left_out: list[str] = []
    # An exact small-letter handle wins over one with capitals.
    for user in sorted(rows, key=lambda u: u.username != u.username.lower()):
        alias = user.username.lower()
        if alias in players:
            left_out.append(user.username)
        else:
            players[alias] = user
    return players, left_out


def _learn_addresses(resource: EconomyResource, there: dict[str, str], players: dict[str, User],
                     fresh: set[str]) -> None:
    """Take over a wallet address that a student linked on this resource."""
    seen = resource.seen_addresses or {}
    for alias, address in there.items():
        user = players.get(alias)
        if user is None or not address or address == user.wallet_address:
            continue
        newly_linked = alias in seen and seen[alias] != address
        if not user.wallet_address or (newly_linked and alias not in fresh):
            user.wallet_address = address
            fresh.add(alias)


def _send_to(resource: EconomyResource, there: dict[str, str], players: dict[str, User]) -> dict:
    body = [{"alias": alias, "address": user.wallet_address or ""} for alias, user in players.items()]
    answer = call(resource, "PUT", "/module/v1/players", {"players": body})
    skipped = answer.get("skipped") or []
    refused = {str(item.get("alias", "")).lower() for item in skipped}
    now_there = dict(there)
    for item in body:
        if item["alias"] not in refused:
            now_there[item["alias"]] = item["address"] or there.get(item["alias"], "")
    resource.seen_addresses = now_there
    return {
        "ok": True, "error": None,
        "players": len(body) - len(refused),
        "added": len(answer.get("added") or []),
        "changed": len(answer.get("changed") or []),
        "skipped": skipped[:100],
        "not_in_list": (answer.get("not_in_list") or [])[:100],
    }


def sync_players(db: Session, org_id: UUID, by: str = "forgerange") -> None:
    """Send the player list to every resource now. Never raises for a resource
    that is down: its last_sync says what happened. The caller commits."""
    with _sync_lock:
        resources = resources_of(db, org_id)
        players, left_out = players_of(db, org_id)
        there: dict[UUID, dict[str, str]] = {}
        errors: dict[UUID, str] = {}
        for resource in resources:
            try:
                rows = call(resource, "GET", "/module/v1/players").get("players") or []
                there[resource.id] = {str(p["alias"]): str(p.get("address") or "") for p in rows}
                resource.info = call(resource, "GET", "/module/v1/info")
            except EconomyError as err:
                errors[resource.id] = str(err)
        fresh: set[str] = set()
        for resource in resources:
            if resource.id not in errors:
                _learn_addresses(resource, there[resource.id], players, fresh)
        for resource in resources:
            result = {"ok": False, "error": errors.get(resource.id)}
            if result["error"] is None:
                try:
                    result = _send_to(resource, there[resource.id], players)
                except EconomyError as err:
                    result["error"] = str(err)
            resource.last_sync = {**result, "by": by, "same_handle": left_out[:100]}
            resource.last_sync_at = datetime.now(timezone.utc)
        db.flush()


def _default_session_factory():
    from app.db import SessionLocal
    return SessionLocal()


def sync_soon(db: Session, org_id: Optional[UUID], by: str = "forgerange",
              session_factory: Optional[Callable] = None) -> None:
    """Send the list a few seconds from now, once, however many changes come in
    the meantime. Does nothing when this organization has no economy."""
    if org_id is None or not resources_of(db, org_id):
        return
    factory = session_factory or _default_session_factory

    def go() -> None:
        with _timer_lock:
            _timers.pop(org_id, None)
        try:
            with factory() as session:
                sync_players(session, org_id, by)
                session.commit()
        except Exception as err:  # noqa: BLE001 - a background send must never crash anything
            print(f"economy: could not send the player list: {err.__class__.__name__}")

    with _timer_lock:
        waiting = _timers.pop(org_id, None)
        if waiting is not None:
            waiting.cancel()
        timer = _timers[org_id] = threading.Timer(DELAY_SECONDS, go)
        timer.daemon = True
        timer.start()


def sync_if_stale(db: Session, org_id: UUID) -> None:
    times = [r.last_sync_at for r in resources_of(db, org_id)]
    limit = datetime.now(timezone.utc) - STALE_AFTER
    if any(t is None or t < limit for t in times):
        with _timer_lock:
            waiting = org_id in _timers
        if not waiting:   # don't push a waiting send further away
            sync_soon(db, org_id)


def cancel_pending() -> None:
    """For tests: forget sends that have not gone out yet."""
    with _timer_lock:
        for timer in _timers.values():
            timer.cancel()
        _timers.clear()


# ------------------------------------------------------------
# What the pages use
# ------------------------------------------------------------

def label(resource: EconomyResource) -> str:
    return str((resource.info or {}).get("resource") or resource.name.capitalize())


def open_url(db: Session, resource: EconomyResource, user: User) -> str:
    """Where the browser goes. A player is signed in; a teacher gets the public page."""
    if user.role != RoleType.player:
        return resource.public_url + "/"
    players, _ = players_of(db, resource.org_id)
    alias = user.username.lower()
    mine = players.get(alias)
    if mine is None or mine.id != user.id:
        raise EconomyError("Another player here has the same handle with other capitals. Ask your teacher.", 409)
    path = f"/module/v1/players/{alias}/enter"
    try:
        answer = call(resource, "POST", path, {})
    except EconomyError as err:
        if err.status != 404:
            raise
        # A login made seconds ago: send this one player, then try again.
        sent = call(resource, "PUT", "/module/v1/players",
                    {"players": [{"alias": alias, "address": user.wallet_address or ""}]})
        if sent.get("skipped"):
            raise EconomyError(f"the handle {user.username} does not work there. A handle has 2 to 20 "
                               "letters, numbers, _ or - and starts with a letter. Ask your teacher.", 409) from None
        answer = call(resource, "POST", path, {})
    target = str(answer.get("path", ""))
    if not ENTER_RE.match(target):
        raise EconomyError("it sent a sign-in link that looks wrong")
    return resource.public_url + target


def live_status(resources: list[EconomyResource]) -> dict[UUID, dict]:
    """Ask every resource how it is, all at the same time. Never raises."""
    def ask(resource: EconomyResource) -> dict:
        try:
            return {**call(resource, "GET", "/module/v1/status"), "error": None}
        except EconomyError as err:
            return {"error": str(err)}

    if not resources:
        return {}
    with ThreadPoolExecutor(max_workers=len(resources)) as pool:
        return dict(zip([r.id for r in resources], pool.map(ask, resources)))


def rig_join(resource: EconomyResource, rig_id: str, rig_class: str, city_system: str) -> str:
    """The one line to run on a Pi. It works once."""
    if not RIG_RE.match(rig_id):
        raise EconomyError("A rig name has small letters, numbers and dashes, up to 20 characters.", 422)
    answer = call(resource, "POST", "/module/v1/rigs/join",
                  {"rig_id": rig_id, "rig_class": rig_class, "city_system": city_system})
    return str(answer.get("command") or "")
