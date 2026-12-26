# app/services/lockdown/setup.py
#
# The parts of "Add server" for a team's Proxmox server that lockdown itself
# doesn't do: the team's bridge, ForgeRange's own login, and trusting the
# range's certificate.
#
# Every step is safe to run again. The root password typed for it is never kept:
# ForgeRange saves the API token made here, which can read and take snapshots.

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from app.services.lockdown import target
from app.services.practice.server_setup import SetupError

USER = "forgerange@pve"
TOKEN = "team"
TOKEN_ID = f"{USER}!{TOKEN}"
ROLE = "ForgeRangeTeam"
# Reading, for "Check permissions" and the health check, and snapshots, which an
# event takes when it starts. (In Proxmox that right also covers going back to one.)
PRIVS = ("Sys.Audit", "VM.Audit", "Datastore.Audit", "Pool.Audit", "SDN.Audit", "VM.Snapshot")

# Published by deploy/classroom/install.sh --ca-root.
ROOT_CERTIFICATE = Path("/etc/forgerange/trust/root_ca.crt")
CERTIFICATE_ON_SERVER = "/usr/local/share/ca-certificates/range-root.crt"


class ServerApi(Protocol):
    def get(self, path: str, /, **params) -> Any: ...
    def post(self, path: str, data: dict | None = None) -> Any: ...
    def put(self, path: str, data: dict | None = None) -> Any: ...
    def delete(self, path: str, **params) -> Any: ...
    def wait_task(self, node: str, upid: str, timeout_s: int) -> None: ...
    def pending_network(self, node: str) -> bool: ...


# ------------------------------------------------------------------ the team's bridge

def free_cards(interfaces: list[dict]) -> list[str]:
    """Network cards that nothing uses yet: not in a bridge or bond, no address, no VLAN on top."""
    used: set[str] = set()
    for i in interfaces:
        for key in ("bridge_ports", "slaves", "ovs_ports", "ovs_bonds"):
            used |= set(str(i.get(key) or "").split())
        used.add(str(i.get("vlan-raw-device") or ""))
        used.add(str(i.get("iface")).split(".")[0] if "." in str(i.get("iface")) else "")
    # A bridge port can be a VLAN on a card (nic0.10): the card is in use too.
    used |= {u.split(".")[0] for u in used}
    return sorted(str(i["iface"]) for i in interfaces
                  if i.get("type") == "eth" and i["iface"] not in used
                  and not any(i.get(k) for k in ("address", "cidr", "address6", "cidr6")))


def bridge_choice(api, node: str) -> dict:
    """Is the team's bridge missing, and which cards could it use?"""
    interfaces = api.get(f"nodes/{node}/network") or []
    missing = target.TEAM_BRIDGE not in {i.get("iface") for i in interfaces}
    return {"missing": missing, "cards": free_cards(interfaces) if missing else []}


def make_bridge(api: ServerApi, node: str, card: str) -> str:
    choice = bridge_choice(api, node)
    if not choice["missing"]:
        return f"{target.TEAM_BRIDGE} is already there"
    if card not in choice["cards"]:
        raise SetupError(f"{card} isn't a free network card on this server.")
    if api.pending_network(node):
        # Applying ours would apply those too, and could cut the server off.
        raise SetupError("This server has network changes that were never applied. In Proxmox, under the node's "
                         "Network page, apply or revert them, then try again.")
    api.post(f"nodes/{node}/network", {"iface": target.TEAM_BRIDGE, "type": "bridge", "autostart": 1,
                                       "bridge_ports": card, "bridge_vlan_aware": 1,
                                       "comments": "The team's network, to its firewall (ForgeRange)"})
    task = api.put(f"nodes/{node}/network")          # "Apply Configuration" in the Proxmox page
    if task:
        api.wait_task(node, str(task), 120)
    return f"{target.TEAM_BRIDGE} made on {card}"


# ------------------------------------------------------------------ ForgeRange's own login

def make_login(api: ServerApi) -> str:
    """The user, its role and a new token. Returns the token's secret."""
    privs = ",".join(PRIVS)
    if ROLE in {r.get("roleid") for r in api.get("access/roles") or []}:
        api.put(f"access/roles/{ROLE}", {"privs": privs})
    else:
        api.post("access/roles", {"roleid": ROLE, "privs": privs})
    if USER not in {u.get("userid") for u in api.get("access/users") or []}:
        api.post("access/users", {"userid": USER, "comment": "ForgeRange (API token only)"})
    api.put("access/acl", {"path": "/", "roles": ROLE, "users": USER})
    path = f"access/users/{USER}/token"
    if TOKEN in {t.get("tokenid") for t in api.get(path) or []}:
        api.delete(f"{path}/{TOKEN}")
    made = api.post(f"{path}/{TOKEN}", {"privsep": 0, "comment": "ForgeRange team server"}) or {}
    if not made.get("value"):
        raise SetupError("Proxmox made ForgeRange's token but did not return its secret.")
    return str(made["value"])


# ------------------------------------------------------------------ trusting the range

def trust_range(shell) -> None:
    """Over SSH as root: make the server trust the range's root certificate, so
    it can reach ForgeRange over HTTPS. shell is a core_build.SshShell."""
    try:
        certificate = ROOT_CERTIFICATE.read_bytes()
    except OSError:
        raise SetupError(f"ForgeRange has no range root certificate ({ROOT_CERTIFICATE}).")
    shell.put(certificate, CERTIFICATE_ON_SERVER, 0o644)
    code, output = shell.run("update-ca-certificates", timeout=60)
    if code != 0:
        raise SetupError("update-ca-certificates failed: " + output.decode(errors="replace").strip()[-200:])
