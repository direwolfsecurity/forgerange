# app/services/self_register.py
#
# Servers that register themselves in the Range inventory.
#
# A student installs the range package direwolf-register and runs
# `dw-register` (no code). ForgeRange picks the team from the address the
# box comes from: the team firewall's NAT makes a box inside it come from
# the team's company network (192.168.105.x), and the Teams page equipment
# says which team has that network. A one-time enrollment code still works
# (`dw-register CODE`), for a box whose address names no team, and red cell
# boxes always use one (dw-redcell enroll CODE). The box sends what it is
# (name, addresses, OS, the services it runs) to POST /api/enroll, and
# ForgeRange:
#
#   - adds the box to the inventory (added_by self_register) or updates it,
#   - gives it to the code's team (blue codes),
#   - saves the services it runs, for the service checker,
#   - answers with the team's marker, which range packages plant.
#
# Nothing secret goes back to the box here. A team's box then asks for a key of
# its own over HTTPS (app/services/box_flags.py). To update the record, run
# dw-register again.

from __future__ import annotations

import hashlib
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService, EnrollmentCode, TeamMarker
from app.models.team_asset import TeamAsset
from app.services.checker_live import OUTSIDE_LABEL, outside_seen
from app.services.range_autoadd import _clean_name, _free_name

# No 0/O, 1/I/L, 2/Z, 5/S, 8/B: easy to read out loud and type.
CODE_LETTERS = "ACDEFGHJKMNPQRTUVWXY34679"
CODE_GROUPS = 3
CODE_GROUP_LEN = 4

MAX_HOURS = 24 * 14
MAX_USES = 50


class EnrollError(Exception):
    """The code is wrong, used up or out of date. One message for all three,
    so a guesser learns nothing."""


class NoTeamError(Exception):
    """No code, and the box's address names no team (or more than one)."""


def now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ codes

def new_code() -> str:
    """A code like KQ7M-4TXA-PH9C (about 55 bits)."""
    groups = []
    for _ in range(CODE_GROUPS):
        groups.append("".join(secrets.choice(CODE_LETTERS) for _ in range(CODE_GROUP_LEN)))
    return "-".join(groups)


def normalize_code(code: str) -> str:
    """What the student typed, the way it was made: capitals, dashes in place."""
    letters = "".join(ch for ch in (code or "").upper() if ch.isalnum())
    size = CODE_GROUP_LEN
    return "-".join(letters[i:i + size] for i in range(0, len(letters), size))


def hash_code(code: str) -> str:
    return hashlib.sha256(normalize_code(code).encode()).hexdigest()


def make_code(
    db: Session,
    *,
    side: str,
    team_id: Optional[UUID],
    hours: int,
    uses: int,
    label: str,
    created_by: Optional[UUID],
) -> tuple[str, EnrollmentCode]:
    """A new code. Returns (the code, its row). The code is shown once."""
    code = new_code()
    row = EnrollmentCode(
        code_hash=hash_code(code),
        side=side,
        team_id=team_id,
        label=label,
        uses_left=uses,
        expires_at=now() + timedelta(hours=hours),
        created_by=created_by,
    )
    db.add(row)
    if team_id is not None:
        team_marker(db, team_id)
    db.flush()
    return code, row


def use_code(db: Session, code: str) -> EnrollmentCode:
    """The code's row, with one use taken off. Raises EnrollError."""
    row = (
        db.query(EnrollmentCode)
        .filter(EnrollmentCode.code_hash == hash_code(code))
        .with_for_update()
        .first()
    )
    if row is None or row.uses_left < 1 or row.expires_at <= now():
        raise EnrollError("That code is wrong, used up or out of date. Ask your teacher for a new one.")
    row.uses_left -= 1
    row.last_used_at = now()
    return row


# ------------------------------------------------------------------ team by address

def team_for_address(db: Session, source_ip: Optional[str]) -> Team:
    """The team whose company network the box comes from: the seat network
    (192.168.105.0/24) of a device given to the team on the Teams page.
    Raises NoTeamError when no team, or more than one, has that network."""
    address = _ip(source_ip) if source_ip else None
    if address is None:
        raise NoTeamError("ForgeRange could not see your server's address.")
    ip = ipaddress.ip_address(address)
    rows = (
        db.query(RangeAsset.seat_network, TeamAsset.team_id)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .filter(RangeAsset.seat_network.isnot(None))
        .all()
    )
    teams = set()
    for network, team_id in rows:
        try:
            net = ipaddress.ip_network(str(network), strict=False)
        except ValueError:
            continue
        if net.version == ip.version and ip in net:
            teams.add(team_id)
    if len(teams) != 1:
        why = "no team has" if not teams else "more than one team has"
        raise NoTeamError(
            f"Your server comes from {address}, and {why} that network on the Teams page. "
            "Ask your teacher to check your team's equipment, or for a code: dw-register CODE."
        )
    return db.get(Team, teams.pop())


# ------------------------------------------------------------------ markers

def team_marker(db: Session, team_id: UUID) -> str:
    """The team's marker, made the first time it is asked for. Range packages
    plant it; the service checker looks for it. Not a secret."""
    row = db.get(TeamMarker, team_id)
    if row is None:
        row = TeamMarker(team_id=team_id, marker=f"dw-{secrets.token_hex(8)}")
        db.add(row)
        db.flush()
    return row.marker


# ------------------------------------------------------------------ the box

def _ip(value) -> Optional[str]:
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return None


def _addresses(box) -> list[dict]:
    out = []
    seen = set()
    for item in box.addresses:
        address = _ip(item.address)
        if address is None or address in seen:
            continue
        seen.add(address)
        out.append({"address": address, "label": item.interface or ""})
    return out


def box_ref(box) -> str:
    """Which box this is, the same every time it registers: a hash of its
    machine-id and host name (a cloned VM keeps the machine-id but gets a new
    name). Only the short name: dw-register sends that, the flag helper sends all of it."""
    raw = f"{box.machine_id.strip().lower()}/{box.hostname.strip().lower().split('.')[0]}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _team_prefix(team: Team) -> str:
    return _clean_name(team.name).lower()


def register_box(db: Session, side: str, team: Optional[Team], box, source_ip: Optional[str]) -> dict:
    """Add or update the box, give it to the team (none for red), save its
    services. The caller commits."""
    host = _clean_name(box.hostname).lower()
    if side == "red":
        name = f"red-{host}"
        zone = "red"
    else:
        prefix = _team_prefix(team)
        name = host if host.startswith(prefix + "-") else f"{prefix}-{host}"
        zone = "seat"

    addresses = _addresses(box)
    mgmt = _ip(box.mgmt_address) if box.mgmt_address else None
    if mgmt is None and addresses:
        mgmt = addresses[0]["address"]
    # Behind static NAT the box comes FROM its outside address (192.168.105.80
    # for 10.9.9.80): keep it, it is where the service checker reaches the box.
    outside = outside_seen(source_ip, addresses) if side != "red" else None
    if outside:
        addresses.append({"address": outside, "label": OUTSIDE_LABEL})

    how = "a code" if getattr(box, "code", "") else "its address"
    notes = f"Registered by dw-register from {source_ip or 'unknown'} (team by {how})"
    ref = box_ref(box)
    # Found only by its own registration, never by name or address: a box
    # must not be able to take over a device someone else added.
    asset = (
        db.query(RangeAsset)
        .filter(RangeAsset.added_by == "self_register", RangeAsset.added_ref == ref)
        .first()
    )
    created = asset is None
    if created:
        asset = RangeAsset(
            name=_free_name(db, name, ref[:6]),
            kind=box.kind,
            zone=zone,
            role="",
            addresses=[],
            build_guide="range: assets/grey/mirrors/packages",
            status="built",
            added_by="self_register",
            added_ref=ref,
        )
        db.add(asset)
    elif asset.zone != zone:
        # A red box re-registered with a blue code (or the other way round).
        asset.zone = zone
    asset.kind = box.kind
    asset.role = box.role or asset.role or ("Red cell Kali" if side == "red" else "")
    asset.platform = box.platform or asset.platform
    asset.mgmt_address = mgmt
    asset.addresses = addresses
    asset.login_user = box.login_user or asset.login_user
    asset.notes = notes
    if asset.status in ("planned", "building", "not_deployed", "retired"):
        asset.status = "built"
    asset.updated_at = now()
    db.flush()

    link = db.get(TeamAsset, asset.id)
    if team is None:
        # Now a red box: it belongs to no team any more.
        if link is not None:
            db.delete(link)
    elif link is None:
        db.add(TeamAsset(asset_id=asset.id, team_id=team.id))
    else:
        link.team_id = team.id

    db.query(AssetService).filter(AssetService.asset_id == asset.id).delete()
    seen = set()
    for svc in box.services:
        address = _ip(svc.address) or mgmt
        key = (svc.service, svc.port, svc.proto)
        if address is None or key in seen:
            continue
        seen.add(key)
        db.add(AssetService(asset_id=asset.id, service=svc.service, address=address,
                            port=svc.port, proto=svc.proto))
    db.flush()

    return {
        "asset_name": asset.name,
        "created": created,
        "side": side,
        "zone": zone,
        "team": team.name if team else None,
        "marker": team_marker(db, team.id) if team else None,
        "services": len(seen),
    }


def services_of(db: Session, asset: RangeAsset) -> list[AssetService]:
    return (
        db.query(AssetService)
        .filter(AssetService.asset_id == asset.id)
        .order_by(AssetService.service, AssetService.port)
        .all()
    )
