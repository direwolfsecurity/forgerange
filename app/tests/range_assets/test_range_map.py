# The network map: how it joins devices by shared networks, and the route.
# Documentation and benchmark addresses only (RFC 5737, RFC 2544).

from app.services.range_map import build_map

from .helpers import CORE, unique


def _a(aid, name, kind, zone="core", **over):
    row = {"id": aid, "name": name, "kind": kind, "zone": zone, "role": "",
           "addresses": [], "mgmt_address": None, "seat_network": None, "status": "built"}
    row.update(over)
    return row


def _small_range():
    return [
        _a("core", "core", "switch", mgmt_address="192.0.2.254", addresses=[
            {"address": "192.0.2.254", "vlan": 120, "label": "WHITECELL"},
            {"address": "198.51.100.254", "vlan": 310, "label": "TRANSIT-1"},
        ]),
        _a("edge", "edge-1", "router", mgmt_address="198.51.100.1", addresses=[
            {"address": "198.51.100.1", "vlan": 310},
            {"address": "203.0.113.1", "prefix": 30},
        ]),
        _a("rt", "rt-101", "router", zone="seat", addresses=[
            {"address": "203.0.113.2", "prefix": 30},
            {"address": "198.18.101.254"},
        ]),
        _a("fw", "fp-101", "firewall", zone="seat", mgmt_address="198.19.12.70",
           seat_network="198.18.101.0/24"),
        _a("pve", "pve-team1", "hypervisor", zone="seat", seat_network="198.18.101.0/24",
           addresses=[{"address": "198.19.35.201", "label": "infrastructure"}]),
        _a("srv", "control", "vm", zone="white", mgmt_address="192.0.2.40",
           addresses=[{"address": "192.0.2.40", "vlan": 120, "label": "WHITECELL"}]),
        _a("pbs", "pbs", "appliance", zone="infrastructure", mgmt_address="198.19.35.7",
           addresses=[{"address": "198.19.35.7", "label": "infrastructure"}]),
    ]


def _nodes(m):
    return {n["id"]: n for n in m["nodes"]}


def test_devices_join_through_shared_networks_down_to_the_team_proxmox():
    m = build_map(_small_range())
    n = _nodes(m)
    assert m["root"] == "core"
    # core -> transit /24 -> edge -> /30 -> team router -> company net -> firewall
    assert n["edge"]["parent"] == "net:198.51.100.0/24"
    assert n["net:203.0.113.0/30"]["parent"] == "edge"
    assert n["rt"]["parent"] == "net:203.0.113.0/30"
    assert n["fw"]["parent"] == "net:198.18.101.0/24"
    # The team Proxmox sits behind its firewall, not on the infrastructure net.
    assert n["pve"]["parent"] == "inside:fw"
    assert n["inside:fw"]["parent"] == "fw"
    assert n["srv"]["parent"] == "net:192.0.2.0/24"


def test_management_networks_never_carry_the_tree():
    m = build_map(_small_range())
    n = _nodes(m)
    assert n["net:198.19.35.0/24"]["mgmt"] is True
    assert n["net:198.19.12.0/24"]["mgmt"] is True
    mgmt = {(l["device"], l["network"]) for l in m["links"] if l["kind"] == "mgmt"}
    assert ("pve", "net:198.19.35.0/24") in mgmt
    assert ("fw", "net:198.19.12.0/24") in mgmt
    # pbs only has a management address: it hangs off that network, on its
    # own part of the map, and the note says the map is not all joined.
    assert n["pbs"]["parent"] == "net:198.19.35.0/24"
    assert n["pbs"]["island"] != n["core"]["island"]
    assert any("not joined" in note for note in m["notes"])


def test_a_network_without_a_router_is_pointed_out():
    rows = _small_range() + [_a("lone", "lonely", "vm", addresses=[{"address": "198.18.50.10"}])]
    m = build_map(rows)
    assert any(note.startswith("198.18.50.0/24") for note in m["notes"])


def test_teams_list_only_handles_and_their_devices():
    teams = [{"id": "t1", "name": "team1", "color": None, "members": ["wolf", "Fox"]},
             {"id": "t2", "name": "empty", "color": None, "members": ["x"]}]
    m = build_map(_small_range(), {"fw": "t1", "pve": "t1"}, teams)
    assert [t["name"] for t in m["teams"]] == ["team1"]
    assert m["teams"][0]["members"] == ["Fox", "wolf"]
    assert m["teams"][0]["devices"] == ["fw", "pve"]
    assert _nodes(m)["fw"]["team_id"] == "t1"


def test_address_with_size_round_trips_through_the_api(client):
    body = unique(CORE)
    body["addresses"] = [{"address": "203.0.113.6/30", "label": "ISP"}]
    res = client.post("/api/range/assets", json=body)
    assert res.status_code == 201, res.text
    assert res.json()["addresses"][0] == {"address": "203.0.113.6", "prefix": 30, "vlan": None, "label": "ISP"}

    res = client.get("/api/range/map")
    assert res.status_code == 200, res.text
    ids = {n["id"] for n in res.json()["nodes"]}
    assert "net:203.0.113.4/30" in ids


def test_bad_size_is_refused(client):
    body = unique(CORE)
    body["addresses"] = [{"address": "203.0.113.6/xx"}]
    assert client.post("/api/range/assets", json=body).status_code == 422
