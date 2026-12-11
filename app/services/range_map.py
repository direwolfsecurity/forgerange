# app/services/range_map.py
#
# The live network map (GET /api/range/map), worked out from the range
# inventory. Nobody draws the map by hand: two devices are joined when
# they have an address on the same IP network. So the map is only as good
# as the addresses in the inventory, and a network with no router on it
# shows up on its own, which is a useful thing to see.
#
# Pure: no database, no network, no clock. The route hands in plain dicts.
#
# How each kind of address joins the map:
#   addresses        -> the device sits on that network (/24 unless the
#                       address says otherwise, like 172.31.101.2/30).
#   seat_network     -> a firewall: its outside network.
#                       anything else: it sits BEHIND the firewall that has
#                       that seat network (a team Proxmox on the inside).
#   mgmt_address     -> a management link, if it is not one of the
#                       addresses already.
# A network is a management network when its addresses are labelled
# infrastructure / mgmt / management / oob, or when only management
# addresses put it on the map. Management links are drawn, but the map's
# tree (the layout) never goes through them, so a team Proxmox stays behind
# its firewall even though it also has an infrastructure address.

from __future__ import annotations

import ipaddress
import re
from collections import deque
from typing import Optional

DEFAULT_PREFIX = 24
MGMT_LABEL_RE = re.compile(r"(?i)\b(infra(structure)?|mgmt|manage(ment)?|oob|out[- ]of[- ]band)\b")

KIND_RANK = {
    "switch": 0, "router": 1, "firewall": 2, "hypervisor": 3, "appliance": 4,
    "vm": 5, "container": 6, "pi": 7, "other": 8,
}


def _ip_key(text: Optional[str]) -> tuple:
    """Sort by IP number, so 192.168.9 comes before 192.168.10."""
    if not text:
        return (1, 0, "")
    try:
        net = ipaddress.ip_network(text, strict=False)
        return (0, int(net.network_address), str(net))
    except ValueError:
        return (1, 0, text)


def _natural(name: str) -> list:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name or "")]


def _network_of(address: str, prefix: Optional[int]) -> Optional[str]:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return None
    size = prefix if prefix is not None else (DEFAULT_PREFIX if ip.version == 4 else 64)
    return str(ipaddress.ip_network(f"{ip}/{size}", strict=False))


class _Net:
    def __init__(self, cidr: str, inside_of: Optional[str] = None):
        self.cidr = cidr
        self.inside_of = inside_of  # firewall device id for an inside network
        self.vlans: dict[int, int] = {}
        self.labels: dict[str, int] = {}
        self.data_votes = 0
        self.mgmt_votes = 0

    @property
    def id(self) -> str:
        return f"inside:{self.inside_of}" if self.inside_of else f"net:{self.cidr}"


def build_map(
    assets: list[dict],
    team_of: Optional[dict[str, str]] = None,
    teams: Optional[list[dict]] = None,
) -> dict:
    """assets: inventory rows as dicts (id, name, kind, zone, role, platform,
    mgmt_address, addresses, seat_network, host, status, login_user,
    oxidized_name). team_of: asset id -> team id. teams: [{id, name, color,
    members: [handles]}]. Returns {root, nodes, links, teams, notes}."""
    team_of = team_of or {}
    teams = teams or []

    nets: dict[str, _Net] = {}
    links: list[dict] = []
    seen_links: set[tuple[str, str]] = set()

    def net_for(cidr: str) -> _Net:
        if cidr not in nets:
            nets[cidr] = _Net(cidr)
        return nets[cidr]

    def add_link(device: str, net: _Net, kind: str, address: Optional[str], role: Optional[str] = None):
        key = (device, net.id)
        if key in seen_links:
            # A device with two addresses on one network: keep one line,
            # and let a data address win over a management one.
            for link in links:
                if link["device"] == device and link["network"] == net.id and kind == "data":
                    link["kind"] = "data"
            return
        seen_links.add(key)
        links.append({"device": device, "network": net.id, "kind": kind,
                      "address": address, "role": role})

    by_id = {str(a["id"]): a for a in assets}
    # Firewalls by the seat (outside) network they guard.
    firewall_by_seat: dict[str, str] = {}
    for a in assets:
        if a.get("kind") == "firewall" and a.get("seat_network"):
            firewall_by_seat.setdefault(str(a["seat_network"]), str(a["id"]))

    notes: list[str] = []

    for a in sorted(assets, key=lambda x: _natural(x.get("name", ""))):
        aid = str(a["id"])
        own: set[str] = set()
        for entry in a.get("addresses") or []:
            address = entry.get("address")
            cidr = _network_of(address, entry.get("prefix")) if address else None
            if cidr is None:
                continue
            own.add(str(address))
            net = net_for(cidr)
            if entry.get("vlan") is not None:
                net.vlans[entry["vlan"]] = net.vlans.get(entry["vlan"], 0) + 1
            label = (entry.get("label") or "").strip()
            mgmt = bool(label and MGMT_LABEL_RE.search(label))
            if label and not mgmt:
                net.labels[label] = net.labels.get(label, 0) + 1
            if mgmt:
                net.mgmt_votes += 1
            else:
                net.data_votes += 1
            add_link(aid, net, "mgmt" if mgmt else "data", str(address))

        seat = a.get("seat_network")
        if seat:
            seat = str(seat)
            if a.get("kind") == "firewall":
                net = net_for(seat)
                net.data_votes += 1
                add_link(aid, net, "data", None, "outside")
            else:
                fw = firewall_by_seat.get(seat)
                if fw and fw != aid:
                    inside_key = f"inside:{fw}"
                    if inside_key not in nets:
                        nets[inside_key] = _Net(f"inside {by_id[fw]['name']}", inside_of=fw)
                    inner = nets[inside_key]
                    inner.data_votes += 1
                    if (fw, inner.id) not in seen_links:
                        add_link(fw, inner, "data", None, "inside")
                    add_link(aid, inner, "data", None, None)
                else:
                    net = net_for(seat)
                    net.data_votes += 1
                    add_link(aid, net, "data", None, None)

        mgmt_address = a.get("mgmt_address")
        if mgmt_address and str(mgmt_address) not in own:
            cidr = _network_of(str(mgmt_address), None)
            if cidr:
                net = net_for(cidr)
                net.mgmt_votes += 1
                add_link(aid, net, "mgmt", str(mgmt_address))

    # A network nobody put a data address on is a management network, and
    # so is one labelled that way more often than not.
    mgmt_net_ids = {
        n.id for n in nets.values()
        if n.data_votes == 0 or n.mgmt_votes > n.data_votes
    }
    for link in links:
        if link["network"] in mgmt_net_ids:
            link["kind"] = "mgmt"

    # ------------------------------------------------------------ the tree
    neighbours: dict[str, list[str]] = {}
    for link in links:
        if link["kind"] != "data":
            continue
        neighbours.setdefault(link["device"], []).append(link["network"])
        neighbours.setdefault(link["network"], []).append(link["device"])

    net_by_id = {n.id: n for n in nets.values()}

    def order_key(node_id: str) -> tuple:
        if node_id in net_by_id:
            n = net_by_id[node_id]
            return (0,) + _ip_key(None if n.inside_of else n.cidr)
        a = by_id[node_id]
        return (1, KIND_RANK.get(a.get("kind"), 9), _ip_key(a.get("mgmt_address") or _first_address(a)), _natural(a["name"]))

    def degree(aid: str) -> int:
        return len(neighbours.get(aid, []))

    root: Optional[str] = None
    cores = [a for a in assets if a.get("kind") == "switch" and a.get("zone") == "core"]
    candidates = cores or [a for a in assets if a.get("kind") in ("switch", "router")] or assets
    if candidates:
        root = str(max(candidates, key=lambda a: (degree(str(a["id"])), -len(_natural(a["name"]))))["id"])

    parent: dict[str, Optional[str]] = {}
    depth: dict[str, int] = {}
    island_of: dict[str, int] = {}
    islands: list[str] = []

    def bfs(start: str, island: int, allow) -> None:
        parent[start] = None
        depth[start] = 0
        island_of[start] = island
        queue = deque([start])
        while queue:
            cur = queue.popleft()
            for nxt in sorted(set(allow(cur)), key=order_key):
                if nxt in parent:
                    continue
                parent[nxt] = cur
                depth[nxt] = depth[cur] + 1
                island_of[nxt] = island
                queue.append(nxt)

    data_neighbours = lambda node: neighbours.get(node, [])  # noqa: E731
    if root is not None:
        islands.append(root)
        bfs(root, 0, data_neighbours)

    # Networks and devices the root can't reach: their own little trees,
    # data networks first (by IP), then management networks, which adopt
    # devices that have nowhere else to go.
    mgmt_children: dict[str, list[str]] = {}
    for link in links:
        if link["kind"] == "mgmt":
            mgmt_children.setdefault(link["network"], []).append(link["device"])

    for n in sorted(nets.values(), key=lambda n: (n.id in mgmt_net_ids,) + _ip_key(None if n.inside_of else n.cidr)):
        if n.id in parent:
            continue
        islands.append(n.id)
        if n.id in mgmt_net_ids:
            def adopt(node, _net=n.id):
                if node == _net:
                    return [d for d in mgmt_children.get(_net, []) if d not in parent]
                return data_neighbours(node)
            bfs(n.id, len(islands) - 1, adopt)
        else:
            bfs(n.id, len(islands) - 1, data_neighbours)

    for a in sorted(assets, key=lambda x: _natural(x.get("name", ""))):
        aid = str(a["id"])
        if aid not in parent:
            islands.append(aid)
            bfs(aid, len(islands) - 1, data_neighbours)

    # ------------------------------------------------------------ order
    # Siblings are put in order by the company network they lead to, so
    # the link 172.31.101.0/30 sits next to 192.168.101.0/24 and 192.168.102
    # comes after it: the map reads by network number, the way the class
    # talks about it. A device's own order key is its first address.
    children: dict[str, list[str]] = {}
    for node_id, up in parent.items():
        if up is not None:
            children.setdefault(up, []).append(node_id)

    def own_key(node_id: str) -> tuple:
        if node_id in net_by_id:
            n = net_by_id[node_id]
            if n.inside_of:
                return (1, 0, "")
            net = ipaddress.ip_network(n.cidr)
            # Small links (/30) borrow the key of what is behind them.
            return _ip_key(n.cidr) if net.prefixlen <= 24 else (1, 0, "")
        a = by_id[node_id]
        return _ip_key(_first_address(a) or a.get("mgmt_address") or a.get("seat_network"))

    sort_key: dict[str, tuple] = {}

    def subtree_key(node_id: str) -> tuple:
        if node_id in sort_key:
            return sort_key[node_id]
        best = own_key(node_id)
        if node_id in net_by_id:
            for child in children.get(node_id, []):
                for grandchild in children.get(child, []):
                    best = min(best, subtree_key(grandchild))
        sort_key[node_id] = best
        return best

    order: dict[str, int] = {}

    def number(node_id: str) -> None:
        order[node_id] = len(order)
        kids = children.get(node_id, [])
        kids.sort(key=lambda k: (subtree_key(k), KIND_RANK.get(by_id.get(k, {}).get("kind"), 0), _natural(by_id[k]["name"]) if k in by_id else []))
        for kid in kids:
            number(kid)

    for start in islands:
        number(start)

    # ------------------------------------------------------------ output
    nodes: list[dict] = []
    for n in nets.values():
        members = [l["device"] for l in links if l["network"] == n.id]
        vlan = max(n.vlans, key=n.vlans.get) if n.vlans else None
        label = max(n.labels, key=n.labels.get) if n.labels else None
        nodes.append({
            "id": n.id,
            "type": "network",
            "cidr": None if n.inside_of else n.cidr,
            "name": n.cidr if not n.inside_of else f"Inside {by_id[n.inside_of]['name']}",
            "vlan": vlan,
            "label": label,
            "mgmt": n.id in mgmt_net_ids,
            "inside_of": n.inside_of,
            "members": len(set(members)),
            "parent": parent.get(n.id),
            "depth": depth.get(n.id, 0),
            "island": island_of.get(n.id, 0),
            "order": order.get(n.id, 0),
        })
    for a in assets:
        aid = str(a["id"])
        nodes.append({
            "id": aid,
            "type": "device",
            "name": a["name"],
            "kind": a.get("kind"),
            "zone": a.get("zone"),
            "role": a.get("role") or "",
            "platform": a.get("platform"),
            "status": a.get("status"),
            "host": a.get("host"),
            "login_user": a.get("login_user"),
            "mgmt_address": str(a["mgmt_address"]) if a.get("mgmt_address") else None,
            "seat_network": str(a["seat_network"]) if a.get("seat_network") else None,
            "team_id": team_of.get(aid),
            "parent": parent.get(aid),
            "depth": depth.get(aid, 0),
            "island": island_of.get(aid, 0),
            "order": order.get(aid, 0),
        })
    nodes.sort(key=lambda x: x["order"])

    for n in nets.values():
        if n.id in mgmt_net_ids or n.inside_of:
            continue
        has_router = any(
            by_id[l["device"]].get("kind") in ("router", "switch", "firewall")
            for l in links if l["network"] == n.id and l["kind"] == "data"
        )
        if not has_router:
            notes.append(f"{n.cidr}: no router, switch or firewall on this network in the inventory")
    if len(islands) > 1:
        notes.append(
            f"{len(islands) - 1} part(s) of the map are not joined to "
            f"{by_id[root]['name'] if root in by_id else 'the core'}: add the missing addresses in the inventory"
        )

    used_teams = {t for t in team_of.values()}
    team_out = []
    for t in teams:
        if t["id"] not in used_teams and not t.get("keep"):
            continue
        team_out.append({
            "id": t["id"],
            "name": t["name"],
            "color": t.get("color"),
            "members": sorted(t.get("members") or [], key=str.lower),
            "devices": sorted((aid for aid, tid in team_of.items() if tid == t["id"]),
                              key=lambda aid: _natural(by_id[aid]["name"]) if aid in by_id else []),
        })
    team_out.sort(key=lambda t: _natural(t["name"]))

    return {
        "root": root,
        "islands": islands,
        "nodes": nodes,
        "links": [{**l, "tree": parent.get(l["device"]) == l["network"] or parent.get(l["network"]) == l["device"]}
                  for l in links],
        "teams": team_out,
        "notes": notes,
    }


def _first_address(a: dict) -> Optional[str]:
    for entry in a.get("addresses") or []:
        if entry.get("address"):
            return str(entry["address"])
    return None
