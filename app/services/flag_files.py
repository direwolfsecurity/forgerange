# app/services/flag_files.py
#
# Event flags on the teams' own boxes. The flag helper on each team's Proxmox
# server (deploy/flag-helper/) asks for its work and reports what it found;
# every decision is made here. When the helper can't write, the box fetches its
# flags itself (app/services/box_flags.py).
#
# - A new flag waits until the helper has read it back from the box. Until then
#   the one before stays current, so a box that is off never costs red a capture.
# - There is no clock of its own: a flag that is due changes when the server's
#   helper asks for work, twice a minute. No helper, no new flags.
# - A flag that was deleted or changed is put back first. The white cell gets an
#   alert and decides the rest.

from __future__ import annotations

import hashlib
import random
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import EventDefense
from app.models.objective import EventFlagAlert, EventObjective, EventObjectiveFlag, FlagHelper
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset
from app.services.self_register import box_ref

# place -> where the file goes, and who may read it. Only root can change either folder.
PLACES = {"user": ("/var/flags/user.txt", "644"), "root": ("/root/root.txt", "600")}
LIVE = ("setup", "running", "paused")

WAIT_S = 30                              # between two visits of a helper
SILENT_AFTER = timedelta(minutes=3)
CHANGE_AFTER_CAPTURE_S = (30, 270)       # with the wait above, within five minutes
SAME_ALERT_FOR = timedelta(minutes=15)   # repeats within this count on one alert

HELPER_VERSION = 2                       # VERSION in deploy/flag-helper/dw-flag-helper
FILES = Path(__file__).resolve().parents[2] / "deploy" / "flag-helper"
PROGRAM, UNIT, CONFIG = ("/usr/local/sbin/dw-flag-helper", "/etc/systemd/system/dw-flag-helper.service",
                         "/etc/dw-flag-helper.json")


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ the helpers

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(db: Session, asset_id) -> str:
    """A new key for this server's helper. The one it had stops working."""
    token = secrets.token_urlsafe(32)
    row = db.get(FlagHelper, asset_id)
    if row is None:
        row = FlagHelper(asset_id=asset_id)
        db.add(row)
    row.token_hash, row.installed_at, row.last_seen = _hash(token), _now(), None
    db.flush()
    return token


def helper_for(db: Session, token: str) -> Optional[FlagHelper]:
    return db.query(FlagHelper).filter(FlagHelper.token_hash == _hash(token)).first()


def helper_state(row: Optional[FlagHelper]) -> str:
    if row is None:
        return "none"
    if row.last_seen is None or row.last_seen < _now() - SILENT_AFTER:
        return "silent"
    return "old" if row.version < HELPER_VERSION else "ok"


def holds_flags(guest: dict) -> bool:
    """Kali boxes are the attackers' own, so they never hold one."""
    return not guest.get("template") and "kali" not in str(guest.get("name", "")).lower()


def servers(db: Session, team_ids: set) -> list[tuple[RangeAsset, Optional[object], Optional[FlagHelper]]]:
    """(server, team id or None, helper): the event's teams' Proxmox servers, and nobody's that have a helper."""
    rows = (db.query(RangeAsset, TeamAsset.team_id, FlagHelper)
            .outerjoin(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
            .outerjoin(FlagHelper, FlagHelper.asset_id == RangeAsset.id)
            .filter(RangeAsset.kind == "hypervisor", RangeAsset.status != "retired").order_by(RangeAsset.name))
    return [(a, t, h) for a, t, h in rows if t in team_ids or (t is None and h is not None)]


def taken_by(db: Session, asset_id, vmid: int, place: str) -> Optional[EventObjective]:
    """The flag that is in this place already, in any event that hasn't ended."""
    return (db.query(EventObjective).join(EventDefense, EventDefense.event_id == EventObjective.event_id)
            .filter(EventObjective.asset_id == asset_id, EventObjective.vmid == vmid, EventObjective.place == place,
                    EventDefense.state.in_(LIVE)).first())


# ------------------------------------------------------------------ changing a flag

def waiting_flag(db: Session, objective_id) -> Optional[EventObjectiveFlag]:
    return (db.query(EventObjectiveFlag)
            .filter(EventObjectiveFlag.objective_id == objective_id, EventObjectiveFlag.waiting.is_(True)).first())


def make_next(db: Session, objective: EventObjective) -> None:
    """Make the next flag, unless one is waiting already."""
    from app.services.objectives import make_flag
    objective.rotate_at = None           # set again once the new one is on the box
    if waiting_flag(db, objective.id) is None:
        db.add(EventObjectiveFlag(objective_id=objective.id, value=make_flag(), made_at=_now(), waiting=True))
        db.flush()


def change_soon(objective: EventObjective) -> None:
    """After a capture: change the flag at a random moment within five minutes.
    An instant change would tell a blue team that watches the file."""
    if objective.place is None:
        return
    soon = _now() + timedelta(seconds=random.uniform(*CHANGE_AFTER_CAPTURE_S))
    objective.rotate_at = min(objective.rotate_at or soon, soon)


def _next_change(defense: EventDefense) -> datetime:
    """Somewhere in the second half of a round. On a fixed beat, a change after a
    capture would stand out."""
    return _now() + timedelta(minutes=defense.round_minutes) * random.uniform(0.5, 1)


# ------------------------------------------------------------------ a helper's visit

def _mine(db: Session, helper: FlagHelper):
    return (db.query(EventObjective, EventDefense)
            .join(EventDefense, EventDefense.event_id == EventObjective.event_id)
            .filter(EventObjective.asset_id == helper.asset_id, EventObjective.vmid.isnot(None),
                    EventDefense.state.in_(LIVE)))


def flag_to_place(db: Session, objective: EventObjective, defense: EventDefense) -> Optional[EventObjectiveFlag]:
    """What belongs on the box now. A flag whose time has come gets its next one here."""
    from app.services.objectives import current_flag
    flag = current_flag(db, objective.id)
    if defense.state == "running" and flag is not None and flag.placed_at is not None:
        if objective.rotate_at is None and waiting_flag(db, objective.id) is None:
            objective.rotate_at = _next_change(defense)       # it was put there before the start
        elif objective.rotate_at is not None and objective.rotate_at <= _now():
            make_next(db, objective)
    return waiting_flag(db, objective.id) or flag


def work(db: Session, helper: FlagHelper, version: int, guests: list[dict]) -> list[dict]:
    """What this server's helper should have on its boxes now. The caller commits."""
    helper.last_seen, helper.version, helper.guests = _now(), version, guests
    out = []
    for objective, defense in _mine(db, helper).with_for_update(of=EventObjective):
        flag = flag_to_place(db, objective, defense)
        if flag is None:
            continue
        path, mode = PLACES[objective.place]
        out.append({"id": str(objective.id), "flag_id": str(flag.id), "vmid": objective.vmid, "path": path,
                    "mode": mode, "value": flag.value})
    db.flush()
    return out


def report(db: Session, helper: FlagHelper, found: list) -> None:
    """What the helper found and did. The caller commits."""
    rows = {o.id: (o, d) for o, d in _mine(db, helper).with_for_update(of=EventObjective)}
    for item in found:
        if item.id in rows:              # else it was removed meanwhile, or isn't this server's
            _one_report(db, *rows[item.id], item)
    db.flush()


def _one_report(db: Session, objective: EventObjective, defense: EventDefense, item) -> None:
    objective.box_checked_at = _now()
    if item.problem:
        objective.box_state, objective.box_detail = item.problem, item.detail
        return
    if item.machine_id and item.hostname:
        objective.box_ref = box_ref(item)
    problem = found_on_box(db, objective, defense, item)
    if problem is not None:
        objective.box_state, objective.box_detail = "failed" if problem else "ok", problem


def found_on_box(db: Session, objective: EventObjective, defense: EventDefense, item) -> Optional[str]:
    """The box was looked at, by the helper or by itself. Returns what is wrong
    ('' = the flag is there), or None if the flag was replaced meanwhile."""
    from app.services.objectives import current_flag, one_more_round
    flag = db.get(EventObjectiveFlag, item.flag_id)
    current = current_flag(db, objective.id)
    if flag is None or flag.objective_id != objective.id or not (flag.waiting or flag is current):
        return None                      # replaced by hand while the helper was at work
    if current is not None and current.placed_at is not None:
        _look_for_trouble(db, objective, item, {current.value, flag.value})
    if not item.written:
        return "The flag did not stay on the box."
    if flag.placed_at is None:
        flag.placed_at = _now()
        if flag.waiting:
            if current is not None:
                current.good_until = one_more_round(defense)
                db.flush()               # before the next line: only one can be the current flag
            flag.waiting = False
        # Not running: it is set at the first visit after the start.
        objective.rotate_at = _next_change(defense) if defense.state == "running" else None
    return ""


def _look_for_trouble(db: Session, objective: EventObjective, item, right: set[str]) -> None:
    """The current flag was on the box. Was it still there?"""
    if item.found == "missing":
        kind = "deleted"
    elif item.found not in right:
        known = db.query(EventObjectiveFlag.id).filter(EventObjectiveFlag.objective_id == objective.id,
                                                       EventObjectiveFlag.value == item.found).first()
        kind = "old" if known else "changed"
    elif item.rights_changed:
        kind = "rights"
    else:
        return
    now = _now()
    last = (db.query(EventFlagAlert)
            .filter(EventFlagAlert.objective_id == objective.id, EventFlagAlert.kind == kind,
                    EventFlagAlert.last_at > now - SAME_ALERT_FOR).order_by(EventFlagAlert.last_at.desc()).first())
    if last is not None:
        last.last_at, last.times = now, last.times + 1
    else:
        db.add(EventFlagAlert(event_id=objective.event_id, objective_id=objective.id, kind=kind, first_at=now,
                              last_at=now))


# ------------------------------------------------------------------ putting the helper on a server

def install(shell, config: str) -> str:
    """Over SSH as root. Returns '' when it works, else what went wrong.
    config: the JSON with ForgeRange's address and the helper's key."""
    code, output = shell.run("command -v python3 && command -v pvesh && command -v pct && command -v qm", timeout=30)
    if code != 0:
        return "python3 or the Proxmox commands are missing on this server."
    shell.put((FILES / "dw-flag-helper").read_bytes(), PROGRAM, 0o755)
    shell.put((FILES / "dw-flag-helper.service").read_bytes(), UNIT, 0o644)
    shell.put(config.encode(), CONFIG, 0o600)
    code, output = shell.run(f"{PROGRAM} --once", timeout=300)
    if code != 0:
        return output.decode(errors="replace").strip()[-300:] or "The helper stopped without saying why."
    code, output = shell.run("systemctl daemon-reload && systemctl enable dw-flag-helper.service && "
                             "systemctl restart dw-flag-helper.service", timeout=60)
    return "" if code == 0 else output.decode(errors="replace").strip()[-300:] or "The service did not start."
