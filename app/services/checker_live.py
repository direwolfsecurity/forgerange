# app/services/checker_live.py
#
# The service checker (range repo, assets/white/checker) is the one place
# that checks services: team servers, and the range's own grey, white and
# red servers. ForgeRange keeps the list of what to check and shows what
# the checker found. It does not ping or connect to services itself any
# more (it still pings hardware, which has no services to check).
#
# What ForgeRange adds to the checker's list:
#   - every self-registered team server's services (asset_services), on top
#     of the path services an admin sent from the Service checker page. They
#     carry step_id "registered", so the next sync replaces them, never the
#     path's own services.
#   - the address the checker can reach: the OUTSIDE address. A team server
#     sits behind its team firewall at 10.9.9.x; every team reuses those
#     networks, so nothing outside the firewall can reach them. With static
#     NAT the server registers FROM its outside address (192.168.105.80), and
#     dw-register's record keeps it (label "outside"). Without it, the ladder
#     rule: the team's company network and the same last number.
#
# The browser never talks to the checker: these functions do, with the
# control token in FORGERANGE_CHECKER_TOKEN.

from __future__ import annotations

import ipaddress
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models import Team
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService, TeamMarker
from app.models.team_asset import TeamAsset
from app.services import checker_feed, team_live

# What the checker accepts (assets/white/checker/checker.py NAME_RE, ID_RE).
TEAM_NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$")
ID_OK = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
REGISTERED = "registered"
OUTSIDE_LABEL = "outside"


# ------------------------------------------------------------------ addresses

def _ip(value) -> Optional[ipaddress.IPv4Address]:
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    return ip if ip.version == 4 else None


def outside_seen(source_ip: Optional[str], addresses: list[dict]) -> Optional[str]:
    """The address a box registered from, when that is its own outside
    address. Static NAT keeps the host number (10.9.9.80 -> 192.168.105.80),
    so the last number matching one of the box's own addresses says so.
    The firewall's own address (plain PAT) doesn't match, and the box's own
    address (no NAT at all) needs no outside one."""
    src = _ip(source_ip)
    if src is None:
        return None
    own = [_ip(a.get("address")) for a in addresses]
    own = [a for a in own if a is not None]
    if src in own:
        return None
    last = str(src).split(".")[-1]
    if any(str(a).split(".")[-1] == last for a in own):
        return str(src)
    return None


def team_networks(assets: list[RangeAsset]) -> list[ipaddress.IPv4Network]:
    out = []
    for a in assets:
        if not a.seat_network:
            continue
        try:
            net = ipaddress.ip_network(str(a.seat_network), strict=False)
        except ValueError:
            continue
        if net.version == 4 and net not in out:
            out.append(net)
    return out


def outside_address(asset: RangeAsset, inside: Optional[str], networks: list[ipaddress.IPv4Network]) -> Optional[str]:
    """Where the checker reaches this server from outside the team firewall."""
    ip = _ip(inside)
    if ip is not None and any(ip in n for n in networks):
        return str(ip)                       # already on the company network: no NAT in between
    for a in asset.addresses or []:
        if a.get("label") == OUTSIDE_LABEL and _ip(a.get("address")):
            return str(_ip(a["address"]))    # seen when it registered
    if ip is not None and len(networks) == 1 and networks[0].prefixlen == 24:
        # The ladder rule: same host number on the team's company network.
        base = str(networks[0].network_address).rsplit(".", 1)[0]
        return f"{base}.{str(ip).split('.')[-1]}"
    return None


# ------------------------------------------------------------------ the list

def service_id(asset_name: str, service: str, port: int, taken: set[str]) -> str:
    """A checker service id for one registered service: instructor-www-website."""
    base = re.sub(r"[^a-z0-9_-]+", "-", f"{asset_name}-{service}".lower()).strip("-_") or "service"
    sid = base[:41]
    if sid in taken:
        sid = f"{base[:35]}-{port}"[:41]
    n = 2
    while sid in taken:
        sid = f"{base[:35]}-{n}"[:41]
        n += 1
    taken.add(sid)
    return sid


def registered(db: Session, team: Team) -> list[dict]:
    """The team's self-registered and hand-added servers' services, as checker
    services. Each carries "asset_id" and "service_row" for ForgeRange's own
    use (the checker ignores keys it doesn't know)."""
    assets = (
        db.query(RangeAsset)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .filter(TeamAsset.team_id == team.id)
        .order_by(RangeAsset.name)
        .all()
    )
    networks = team_networks(assets)
    by_id = {a.id: a for a in assets}
    rows = []
    if by_id:
        rows = (
            db.query(AssetService)
            .filter(AssetService.asset_id.in_(list(by_id)))
            .order_by(AssetService.asset_id, AssetService.port, AssetService.service)
            .all()
        )
    taken: set[str] = set()
    out = []
    for svc in rows:
        asset = by_id[svc.asset_id]
        address = outside_address(asset, str(svc.address), networks)
        check = re.sub(r"[^a-z0-9_-]+", "-", svc.service.lower())[:41]
        out.append({
            "id": service_id(asset.name, svc.service, svc.port, taken),
            "title": f"{svc.service} on {asset.name}",
            "address": address,
            "ports": [f"{svc.proto}/{svc.port}"],
            "source": "grey",
            # Team firewalls usually drop ping from outside; the handshake proves it answers.
            "ping": False,
            "step_id": REGISTERED,
            "check": check if ID_OK.match(check) else None,
            "asset_id": str(asset.id),
            "service_row": str(svc.id),
        })
    return out


def _for_checker(service: dict) -> dict:
    keep = {k: v for k, v in service.items() if k not in ("asset_id", "service_row") and v is not None}
    return keep


def merged(db: Session, current: dict) -> tuple[dict, list[str]]:
    """The checker's current list with every team's registered services
    replaced by today's. Teams with no path services yet join with only
    their registered ones. Teams the checker can't name are left out."""
    teams_by_name = {t["name"]: t for t in current.get("teams") or []}
    left_out = []
    for team in db.query(Team).order_by(Team.name).all():
        mine = registered(db, team)
        entry = teams_by_name.get(team.name)
        if entry is None:
            if not mine:
                continue
            if not TEAM_NAME_OK.match(team.name):
                left_out.append(team.name)
                continue
            entry = {"team_id": str(team.id), "name": team.name, "seat": None, "vars": {}, "services": []}
            teams_by_name[team.name] = entry
        path_ids = {s["id"] for s in entry["services"] if s.get("step_id") != REGISTERED}
        path_targets = {(s.get("address"), p) for s in entry["services"] if s.get("step_id") != REGISTERED
                        for p in s.get("ports") or []}
        services = [s for s in entry["services"] if s.get("step_id") != REGISTERED]
        for s in mine:
            if s["id"] in path_ids or (s["address"], s["ports"][0]) in path_targets:
                continue                       # the path already checks it
            services.append(_for_checker(s))
        entry["services"] = services
        marker = db.get(TeamMarker, team.id)
        if marker:
            entry["vars"] = dict(entry.get("vars") or {}, marker=marker.marker)
    data = {
        "path_key": current.get("path_key") or "",
        "version": current.get("version") or "",
        "teams": [_clean_team(t) for t in teams_by_name.values()],
    }
    return data, left_out


def _clean_team(team: dict) -> dict:
    """Only the keys the checker's services list takes back."""
    return {
        "team_id": team.get("team_id") or "",
        "name": team["name"],
        "seat": team.get("seat"),
        "vars": team.get("vars") or {},
        "services": [
            {k: v for k, v in s.items()
             if k in ("id", "title", "address", "ports", "source", "ping", "since", "step_id", "vars", "check", "public")
             and v is not None}
            for s in team.get("services") or []
        ],
    }


def sync(db: Session) -> dict:
    """Put today's registered services into the checker's list. Raises
    checker_feed.CheckerError when the checker can't be reached."""
    current = checker_feed.call("GET", "/v1/services")
    data, left_out = merged(db, current)
    result = checker_feed.call("POST", "/v1/services", data)
    result["left_out"] = left_out
    return result


# ------------------------------------------------------------------ what the checker found

def live(team_name: Optional[str] = None, cell: Optional[str] = None) -> dict:
    query = []
    if team_name:
        query.append("team=" + _q(team_name))
    if cell:
        query.append("cell=" + _q(cell))
    return checker_feed.call("GET", "/v1/live" + ("?" + "&".join(query) if query else ""))


def history(team_name: Optional[str] = None, hours: Optional[float] = None) -> dict:
    query = []
    if team_name:
        query.append("team=" + _q(team_name))
    if hours:
        query.append(f"hours={hours:g}")
    return checker_feed.call("GET", "/v1/history" + ("?" + "&".join(query) if query else ""))


def entry_for(service: dict, entries: list[dict]) -> Optional[dict]:
    """The checker's result for one of a team's registered services.
    `entries` are that team's only."""
    for e in entries:
        if e["service"] == service["id"]:
            return e
    # The path's own service checks the same thing (website at .80).
    return next((e for e in entries if e.get("address") == service["address"]
                 and e["service"] == (service.get("check") or "")), None)


def server_states(db: Session) -> dict[str, dict]:
    """Every team server's state by asset id, from what the checker found
    last. A server with no result yet is not in here. Raises
    checker_feed.CheckerError when the checker can't be reached."""
    per_team: dict[str, list[dict]] = {}
    for e in live()["entries"]:
        per_team.setdefault(e.get("team") or "", []).append(e)
    per_asset: dict[str, list[dict]] = {}
    for team in db.query(Team).filter(Team.name.in_(list(per_team))).all():
        for s in registered(db, team):
            found = team_live.from_entry(entry_for(s, per_team[team.name]))
            per_asset.setdefault(s["asset_id"], []).append(found)
    return {asset_id: team_live.worst(lives) for asset_id, lives in per_asset.items()}


def _q(text: str) -> str:
    from urllib.parse import quote

    return quote(text, safe="")


def check_now(team_name: str, address: Optional[str] = None) -> dict:
    """Unscored check of a team (or one of its servers). The checker allows
    each button once a minute and answers 429 with the seconds to wait."""
    body: dict = {"team": team_name}
    if address:
        body["address"] = address
    return checker_feed.call("POST", "/v1/check", body, timeout=120)
