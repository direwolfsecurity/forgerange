# app/services/team_snapshots.py
#
# Proxmox snapshots of every VM and container on an event team's own Proxmox
# server, taken when a defense event starts. Later a team can be put back to
# that point (for example a reset bought with ClassCoin).
#
# Which server is the team's: a hypervisor on the team's equipment (Range
# Inventory) whose management address is a Proxmox server ForgeRange has a
# login for (Admin > Proxmox, any role). A team without one is reported and
# skipped; it never stops the event from starting.
#
# Snapshots are asked for and not waited on: Proxmox runs them as tasks.

from __future__ import annotations

import ipaddress
import re
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.models import ProxmoxNode
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset

SNAP_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,39}$")


def _host(value) -> Optional[str]:
    if value is None:
        return None
    try:
        return str(ipaddress.ip_interface(str(value)).ip)
    except ValueError:
        return None


def team_servers(db: Session, team_id) -> list[tuple[RangeAsset, Optional[ProxmoxNode]]]:
    """The team's hypervisors, each with the Proxmox login that matches it (or None)."""
    assets = (db.query(RangeAsset).join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
              .filter(TeamAsset.team_id == team_id, RangeAsset.kind == "hypervisor").all())
    nodes = {_host(n.ip_address): n for n in db.query(ProxmoxNode).all()}
    out = []
    for asset in assets:
        out.append((asset, nodes.get(_host(asset.mgmt_address))))
    return out


def _default_client(node_id):
    from runtime.proxmox_client import ProxmoxClient
    return ProxmoxClient(str(node_id))


def snapshot_team(db: Session, team, snapname: str, note: str,
                  client_for: Callable = _default_client) -> list[str]:
    """Ask Proxmox to snapshot every guest on the team's servers. One line per thing done or skipped."""
    if not SNAP_RE.match(snapname):
        raise ValueError("bad snapshot name")
    lines: list[str] = []
    servers = team_servers(db, team.id)
    if not servers:
        return [f"{team.name}: no Proxmox server on the team's equipment, no snapshots"]
    for asset, node in servers:
        if node is None:
            lines.append(f"{team.name}: {asset.name} has no Proxmox login in ForgeRange (Admin > Proxmox), "
                         "no snapshots")
            continue
        try:
            pve = client_for(node.id)
            guests = [g for g in pve.list_guests() if not g.get("template")]
        except Exception as err:   # a server that is off must not stop the start
            lines.append(f"{team.name}: {asset.name} did not answer ({type(err).__name__}), no snapshots")
            continue
        if not guests:
            lines.append(f"{team.name}: {asset.name} has no VMs or containers")
            continue
        for g in guests:
            kind = "lxc" if g.get("type") == "lxc" else "qemu"
            vmid, where = g.get("vmid"), g.get("node")
            label = f"{g.get('name') or vmid} ({kind} {vmid})"
            try:
                pve.api_post(f"nodes/{where}/{kind}/{vmid}/snapshot",
                             {"snapname": snapname, "description": note[:200]})
                lines.append(f"{team.name}: snapshot {snapname} of {label} started")
            except Exception as err:
                lines.append(f"{team.name}: {label} snapshot failed: {str(err)[:160]}")
    return lines


def event_snapname(event_id) -> str:
    """Proxmox snapshot name for a defense event's start: dw_ev<8 hex>_start."""
    return "dw_ev" + str(event_id).replace("-", "")[:8] + "_start"
