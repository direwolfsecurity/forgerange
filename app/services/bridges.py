# app/services/bridges.py
#
# Rules for which Proxmox bridges may join the session pool (network_bridges).
# A pooled bridge is handed to a session and its VMs are attached to it, so a
# bridge that carries the host's own management address, or that a protected
# guest is already using, must never be offered. Pure: no I/O.

import re

BRIDGE_TYPES = ("bridge", "OVSBridge")
_NET_KEY = re.compile(r"^net\d+$")


def is_bridge(iface: dict) -> bool:
    return iface.get("type") in BRIDGE_TYPES


def is_management(iface: dict) -> bool:
    """A bridge with an IP address or gateway is how the host is reached.
    Session bridges are address-less and isolated."""
    return any(iface.get(k) for k in ("address", "cidr", "gateway", "address6", "cidr6", "gateway6"))


def bridges_in_config(config: dict) -> set[str]:
    """Bridges a guest's NICs are attached to, from its Proxmox config.

    qemu: net0 = "virtio=AA:BB:..,bridge=vmbr1,firewall=1"
    lxc:  net0 = "name=eth0,bridge=vmbr1,ip=dhcp"
    """
    found: set[str] = set()
    for key, value in config.items():
        if not _NET_KEY.match(key) or not isinstance(value, str):
            continue
        for part in value.split(","):
            k, _, v = part.partition("=")
            if k.strip() == "bridge" and v.strip():
                found.add(v.strip())
    return found


def registrable(
    *, management: bool, in_pool: bool, marked: list[str], verified: bool
) -> tuple[bool, str | None]:
    """May this bridge be added to the session pool? (ok, reason if not)

    `marked` names guests marked platform/development/city that are attached.
    `verified` is False when any guest's config could not be read: fail closed.
    """
    if in_pool:
        return False, "It is already in the session pool."
    if management:
        return False, "It carries the node's management address; sessions must never use it."
    if marked:
        return False, f"In use by protected guest(s): {', '.join(marked)}."
    if not verified:
        return False, "Could not verify what is attached to bridges (a guest's config was unreadable)."
    return True, None
