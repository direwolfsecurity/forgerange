# app/services/box_flags.py
#
# The backup way for event flags: a box that ran dw-register has a key of its
# own and fetches its flags over HTTPS (dw-flags, range package
# direwolf-register). It gets one only when
#   - the box isn't on a Proxmox server with a helper (a Pi, for example), or
#   - the helper on its server can't write the flag right now.
# So a player with root can't use the key to see a flag any sooner than on the box.
#
# Any user on a box can read its machine-id and name, which is all it takes to
# register. So while a box holds flags in an event, a new key needs the old one,
# or the white cell. Else a red player without root could ask for the root flag.

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.defense import EventDefense
from app.models.objective import BoxKey, EventObjective, FlagHelper
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.services import flag_files
from app.services.self_register import box_ref

WAIT_S = 30             # between two visits of a box that holds flags
IDLE_WAIT_S = 120       # and of one that holds none
OPEN_FOR = timedelta(minutes=30)


class KeyRefused(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ which box

def registered(db: Session, ref: str) -> Optional[RangeAsset]:
    if not ref:
        return None
    return (db.query(RangeAsset)
            .filter(RangeAsset.added_by == "self_register", RangeAsset.added_ref == ref).first())


def _team_of(db: Session, asset_id):
    return db.query(TeamAsset.team_id).filter(TeamAsset.asset_id == asset_id).scalar()


def _on(db: Session, asset: RangeAsset):
    """The flags on this box in events that haven't ended, whichever team they are for."""
    return (db.query(EventObjective, EventDefense)
            .join(EventDefense, EventDefense.event_id == EventObjective.event_id)
            .filter(EventObjective.place.isnot(None), EventDefense.state.in_(flag_files.LIVE),
                    or_(and_(EventObjective.vmid.is_(None), EventObjective.asset_id == asset.id),
                        and_(EventObjective.vmid.isnot(None), EventObjective.box_ref == asset.added_ref))))


def _flags_of(db: Session, asset: RangeAsset):
    """The ones it may fetch: only its own team's."""
    return _on(db, asset).filter(EventObjective.team_id == _team_of(db, asset.id))


def may_register(db: Session, box, team) -> bool:
    """A box that holds flags stays with its team: a copy of its machine-id and
    name must not take it away in the middle of an event."""
    asset = registered(db, box_ref(box))
    return asset is None or _team_of(db, asset.id) == (team.id if team else None) or _on(db, asset).first() is None


def box_of(db: Session, objective: EventObjective) -> Optional[RangeAsset]:
    """The registered box this flag is on, or None: it never ran dw-register, or for another team."""
    if objective.vmid is None:
        return db.get(RangeAsset, objective.asset_id) if objective.asset_id else None
    asset = registered(db, objective.box_ref)
    return asset if asset is not None and _team_of(db, asset.id) == objective.team_id else None


def key_state(db: Session, objective: EventObjective) -> str:
    """Can the box fetch this flag itself? unregistered, none (no key),
    open (it may ask for one now) or yes."""
    asset = box_of(db, objective)
    if asset is None:
        return "unregistered"
    row = db.get(BoxKey, asset.id)
    if row is not None and row.token_hash:
        return "yes"
    return "open" if row is not None and row.open_until and row.open_until > _now() else "none"


# ------------------------------------------------------------------ the key

def new_key(db: Session, box, old_token: str) -> tuple[RangeAsset, str]:
    """A key for the box that just registered. Its old one stops working. The
    caller commits. Raises KeyRefused."""
    asset = registered(db, box_ref(box))
    if asset is None or asset.zone == "red":
        raise KeyRefused("Register this box first: dw-register")
    if "kali" in box.hostname.lower():
        raise KeyRefused("Kali boxes never hold flags, so they need no key.")
    # One at a time per box, so two requests can't both count as the first.
    db.query(RangeAsset.id).filter(RangeAsset.id == asset.id).with_for_update().one()
    row = db.get(BoxKey, asset.id, populate_existing=True)
    proven = bool(row and row.token_hash and old_token and secrets.compare_digest(row.token_hash, _hash(old_token)))
    opened = bool(row and row.open_until and row.open_until > _now())
    if not (proven or opened) and _on(db, asset).first() is not None:
        raise KeyRefused("This box holds flags in an event, so the white cell has to allow it: the button "
                         "'Allow a box key' on Defense scoring. Then run dw-register again.")
    token = secrets.token_urlsafe(32)
    if row is None:
        row = BoxKey(asset_id=asset.id)
        db.add(row)
    row.token_hash, row.made_at, row.last_seen, row.open_until = _hash(token), _now(), None, None
    db.flush()
    return asset, token


def open_for_key(db: Session, objective: EventObjective) -> bool:
    """For OPEN_FOR the box may ask for a key, its first one too. One it has stops working now."""
    asset = box_of(db, objective)
    if asset is None:
        return False
    row = db.get(BoxKey, asset.id)
    if row is None:
        row = BoxKey(asset_id=asset.id)
        db.add(row)
    row.token_hash, row.open_until = None, _now() + OPEN_FOR
    db.flush()
    return True


def key_for(db: Session, token: str) -> Optional[BoxKey]:
    return db.query(BoxKey).filter(BoxKey.token_hash == _hash(token)).first()


# ------------------------------------------------------------------ a box's visit

def helper_copes(db: Session, objective: EventObjective) -> bool:
    """Is the helper looking after this flag? Not when it is silent or found a problem."""
    helper = db.get(FlagHelper, objective.asset_id) if objective.asset_id else None
    return flag_files.helper_state(helper) in ("ok", "old") and objective.box_state in ("", "ok")


def _to_do(db: Session, asset: RangeAsset) -> tuple[bool, list]:
    """(does it hold any flags, the ones it has to look after itself)"""
    rows = _flags_of(db, asset).with_for_update(of=EventObjective).all()
    return bool(rows), [(o, d) for o, d in rows if o.vmid is None or not helper_copes(db, o)]


def work(db: Session, key: BoxKey) -> dict:
    """What this box should have now. The caller commits."""
    key.last_seen = _now()
    holds_any, rows = _to_do(db, db.get(RangeAsset, key.asset_id))
    flags = []
    for objective, defense in rows:
        flag = flag_files.flag_to_place(db, objective, defense)
        if flag is not None:
            flags.append({"id": str(objective.id), "flag_id": str(flag.id), "place": objective.place,
                          "value": flag.value})
    db.flush()
    return {"wait": WAIT_S if holds_any else IDLE_WAIT_S, "flags": flags}


def report(db: Session, key: BoxKey, found: list) -> None:
    """What the box found and did. The caller commits."""
    rows = {o.id: (o, d) for o, d in _to_do(db, db.get(RangeAsset, key.asset_id))[1]}
    for item in found:
        if item.id not in rows:
            continue
        objective, defense = rows[item.id]
        problem = item.detail or "The box could not write it." if item.problem else \
            flag_files.found_on_box(db, objective, defense, item)
        if problem is not None:
            objective.self_checked_at, objective.self_detail = _now(), problem
    db.flush()


def fresh(objective: EventObjective) -> bool:
    return objective.self_checked_at is not None and objective.self_checked_at > _now() - flag_files.SILENT_AFTER


# ------------------------------------------------------------------ where flags can go

def boxes(db: Session, team_ids: set, with_helper: set) -> list[tuple[RangeAsset, object, BoxKey]]:
    """Registered boxes of these teams that can only be reached this way: those
    that aren't VMs or containers, and all of them on a team without a helper."""
    rows = (db.query(RangeAsset, TeamAsset.team_id, BoxKey)
            .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id).join(BoxKey, BoxKey.asset_id == RangeAsset.id)
            .filter(TeamAsset.team_id.in_(team_ids), RangeAsset.added_by == "self_register",
                    RangeAsset.zone != "red", RangeAsset.status != "retired").order_by(RangeAsset.name))
    return [(a, t, k) for a, t, k in rows
            if "kali" not in a.name.lower() and (a.kind not in ("vm", "container") or t not in with_helper)]
