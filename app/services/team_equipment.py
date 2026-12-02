# app/services/team_equipment.py
#
# Helpers for range equipment given to teams: who may act on a team, the
# seat number rangeplay uses, and rangeplay's teams.csv. No routes here.

from __future__ import annotations

import ipaddress
import re
from typing import Iterable, Optional

from fastapi import HTTPException

from app.core.capabilities import has_capability, resolve_capabilities
from app.core.policies import assert_can_read_teams, assert_can_write_teams
from app.models import Team
from app.models.range_asset import RangeAsset

SEAT_NAME_RE = re.compile(r"^fp-(\d+)$")


def is_platform_admin(user) -> bool:
    caps = resolve_capabilities(user=user, org_id=getattr(user, "org_id", None))
    return has_capability(caps, "platform:admin")


def assert_team_access(user, team: Team, *, write: bool) -> None:
    """teams:read / teams:write in the team's own organization."""
    if is_platform_admin(user):
        return
    # A team with no org belongs to no one but the platform admin.
    if team.org_id is None or team.org_id != getattr(user, "org_id", None):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    if write:
        assert_can_write_teams(user=user, org_id=team.org_id)
    else:
        assert_can_read_teams(user=user, org_id=team.org_id)


def seat_of(asset: RangeAsset) -> Optional[int]:
    """rangeplay's seat number: 101 for seat network 192.168.101.0/24, or
    the number in a name like fp-101."""
    if asset.seat_network:
        try:
            net = ipaddress.ip_network(str(asset.seat_network))
        except ValueError:
            net = None
        if net is not None and net.version == 4 and net.prefixlen == 24:
            return int(str(net.network_address).split(".")[2])
    match = SEAT_NAME_RE.match(asset.name or "")
    return int(match.group(1)) if match else None


def rangeplay_team_name(name: str) -> str:
    """The group name rangeplay makes from a team name (team_<this>)."""
    return re.sub(r"[^a-z0-9_]", "_", name.strip().lower())


def teams_csv(rows: Iterable[tuple[str, RangeAsset]]) -> str:
    """rangeplay's /etc/direwolf-ansible/teams.csv: one team,seat per line.

    rows: (team name, asset). Devices without a seat number are listed as
    comments, so nothing is silently dropped."""
    lines = [
        "# teams.csv for rangeplay (/etc/direwolf-ansible/teams.csv).",
        "# Written by ForgeRange from its teams. One team,seat per line.",
    ]
    skipped: list[str] = []
    seen_names: dict[str, str] = {}
    warned: set[tuple[str, str]] = set()
    out: list[tuple[str, int]] = []
    for team_name, asset in rows:
        group = rangeplay_team_name(team_name)
        other = seen_names.setdefault(group, team_name)
        if other != team_name and (other, team_name) not in warned:
            warned.add((other, team_name))
            lines.append(
                f"# WARNING: teams {other!r} and {team_name!r} both become team_{group} in rangeplay"
            )
        seat = seat_of(asset)
        if seat is None:
            skipped.append(f"{team_name}: {asset.name}")
            continue
        out.append((group, seat))
    for group, seat in sorted(set(out)):
        lines.append(f"{group},{seat}")
    for s in skipped:
        lines.append(f"# no seat number, left out: {s}")
    return "\n".join(lines) + "\n"
