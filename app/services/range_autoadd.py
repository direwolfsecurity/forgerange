# app/services/range_autoadd.py
#
# ForgeRange adds what it builds to the Range inventory itself, so nobody
# keeps a device list by hand: a Proxmox server added on Admin > Proxmox, a
# practice server it set up, the practice backup server, and every grey core
# box "Build the grey core" made.
#
# A device already in the inventory (typed in by hand, or from the old CSV
# import) is found by its address or name and kept: ForgeRange then only
# fills in what is empty and moves its status forward. It never renames a
# device or overwrites what a person wrote.
#
# No passwords, ever (the inventory has no field for one).

from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.models.range_asset import RangeAsset

# Status only moves forward when ForgeRange builds something again.
STATUS_ORDER = ["planned", "building", "built", "verified"]
NAME_OK = re.compile(r"[^A-Za-z0-9._-]+")

ROLE_WORDS = {
    "practice": "Proxmox server: practice labs",
    "infrastructure": "Proxmox server: grey and white core",
    "red": "Proxmox server: player red",
    "blue": "Proxmox server: player blue",
}

# What each grey core box is (core/core.conf in the range repo).
CORE_BOX_ROLES = {
    "root-a": "Root DNS primary + registrar (nic.lab)",
    "root-b": "Root DNS secondary",
    "resolver": "Range resolver (the range's 8.8.8.8)",
    "rdns": "Reverse DNS (a.in-addr-servers.arpa)",
    "ca": "Range CA (ca.lab)",
    "check": "Connectivity checks (check.lab)",
    "whois": "whois.lab",
    "geoip": "geoip.lab",
    "mqtt": "MQTT broker (mqtt.lab)",
    "mirror": "Package mirror (mirror.lab)",
    "syslog": "Syslog (syslog.lab)",
    "control": "greyctl range control",
    "checker": "Service checker",
}


def _ip(value: Optional[str]) -> Optional[str]:
    try:
        return str(ipaddress.ip_address((value or "").strip()))
    except ValueError:
        return None


def _clean_name(name: str) -> str:
    name = NAME_OK.sub("-", (name or "").strip()).strip("-.")[:63]
    return name or "device"


def _uses_address(asset: RangeAsset, address: str) -> bool:
    if asset.mgmt_address is not None and str(asset.mgmt_address) == address:
        return True
    return any(str(a.get("address")) == address for a in (asset.addresses or []))


def belongs_to_another(db: Session, address: str, added_ref: str) -> bool:
    """Does a device other than this one have the address? A test grey stays
    inside its host, so it uses the same addresses as the live one."""
    return any(_uses_address(a, address) and a.added_ref != added_ref for a in db.query(RangeAsset).all())


def _find(db: Session, added_by: str, added_ref: str, name: str, address: Optional[str]) -> Optional[RangeAsset]:
    """The device this is, if the inventory has it already."""
    found = (
        db.query(RangeAsset)
        .filter(RangeAsset.added_by == added_by, RangeAsset.added_ref == added_ref)
        .first()
    )
    if found is not None:
        return found
    if address:
        for asset in db.query(RangeAsset).all():
            if _uses_address(asset, address):
                return asset
    by_name = db.query(RangeAsset).filter(RangeAsset.name == name).first()
    # Same name, but somewhere else: a different device. Only take it when it
    # has no address yet (a "planned" row typed in before the build).
    if by_name is not None and (address is None or by_name.mgmt_address is None):
        return by_name
    return None


def _free_name(db: Session, name: str, extra: str) -> str:
    """name, or name-<extra> (then -2, -3 ...) if another device has it."""
    taken = {n for (n,) in db.query(RangeAsset.name).all()}
    if name not in taken:
        return name
    candidate = _clean_name(f"{name}-{extra}") if extra else name
    number = 2
    base = candidate
    while candidate in taken:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def _forward(current: str, wanted: str) -> str:
    """The later of two statuses. A not_deployed or retired device that was
    just built again is back in use."""
    if current not in STATUS_ORDER:
        return wanted
    if wanted not in STATUS_ORDER:
        return current
    return max(current, wanted, key=STATUS_ORDER.index)


def record_asset(
    db: Session,
    *,
    added_by: str,
    added_ref: str,
    name: str,
    kind: str,
    zone: str,
    role: str = "",
    platform: Optional[str] = None,
    mgmt_address: Optional[str] = None,
    host: Optional[str] = None,
    login_user: Optional[str] = None,
    build_guide: Optional[str] = None,
    status: str = "built",
    notes: str = "",
) -> tuple[RangeAsset, bool]:
    """Add a device ForgeRange built, or bring the existing row up to date.
    Returns (asset, created). The caller commits."""
    address = _ip(mgmt_address)
    name = _clean_name(name)
    now = datetime.now(timezone.utc)
    asset = _find(db, added_by, added_ref, name, address)
    if asset is None:
        asset = RangeAsset(
            name=_free_name(db, name, host or added_ref),
            kind=kind,
            zone=zone,
            role=role,
            platform=platform,
            mgmt_address=address,
            addresses=[],
            host=host,
            login_user=login_user,
            build_guide=build_guide,
            status=status,
            notes=notes,
            added_by=added_by,
            added_ref=added_ref,
        )
        db.add(asset)
        db.flush()
        return asset, True

    # Known already: fill in only what is empty, move the status forward.
    if asset.mgmt_address is None and address:
        asset.mgmt_address = address
    for field, value in (("role", role), ("platform", platform), ("host", host),
                         ("login_user", login_user), ("build_guide", build_guide)):
        if value and not getattr(asset, field):
            setattr(asset, field, value)
    asset.status = _forward(asset.status, status)
    if asset.added_ref is None and asset.added_by in ("hand", "import"):
        # Remember the link, so a renamed or re-addressed row is still found.
        clash = (
            db.query(RangeAsset)
            .filter(RangeAsset.added_by == added_by, RangeAsset.added_ref == added_ref)
            .first()
        )
        if clash is None:
            asset.added_by, asset.added_ref = added_by, added_ref
    asset.updated_at = now
    db.flush()
    return asset, False


# ------------------------------------------------------------ the builders

def record_proxmox_server(db: Session, node, *, added_by: str = "proxmox_server") -> tuple[RangeAsset, bool]:
    """A Proxmox server added on Admin > Proxmox, or set up as a practice server."""
    address = _ip(str(node.ip_address))
    return record_asset(
        db,
        added_by=added_by,
        added_ref=str(node.id),
        name=node.name or f"pve-{address or node.id}",
        kind="hypervisor",
        zone="infrastructure",
        role=ROLE_WORDS.get(node.role or "", "Proxmox server"),
        platform="Proxmox VE",
        mgmt_address=address,
        login_user="root",
        status="built",
    )


def record_backup_server(db: Session, server: str) -> tuple[RangeAsset, bool]:
    """The practice labs backup server (Proxmox Backup Server)."""
    address = _ip(server)
    return record_asset(
        db,
        added_by="backup_server",
        added_ref=server,
        name="pbs" if address else server.split(".")[0],
        kind="appliance",
        zone="infrastructure",
        role="Proxmox Backup Server: practice lab templates",
        platform="Proxmox Backup Server",
        mgmt_address=address,
        login_user="root",
        notes="" if address else f"Reached by name: {server}",
        status="built",
    )


def record_core_box(db: Session, *, host: str, box: dict, status: str) -> tuple[RangeAsset, bool]:
    """One grey core container from build-core.sh ("@@asset NAME CTID IP NET")."""
    net = box.get("net", "grey")
    return record_asset(
        db,
        added_by="core_build",
        added_ref=f"{host}/{box['ctid']}",
        name=box["name"],
        kind="container",
        zone="white" if net == "white" else "grey",
        role=CORE_BOX_ROLES.get(box["name"], "Grey core box"),
        platform=f"Ubuntu 24.04 container (CT {box['ctid']})",
        mgmt_address=box.get("ip"),
        host=host,
        login_user="root",
        build_guide="range: core/build-core.sh",
        status=status,
    )


def record_core_host(db: Session, host: str) -> tuple[RangeAsset, bool]:
    """The Proxmox host the grey core was built on."""
    return record_asset(
        db,
        added_by="core_build",
        added_ref=f"host:{host}",
        name=f"pve-{host}",
        kind="hypervisor",
        zone="infrastructure",
        role="Proxmox server: grey and white core",
        platform="Proxmox VE",
        mgmt_address=host,
        login_user="root",
        status="built",
    )
