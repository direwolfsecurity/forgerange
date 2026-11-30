# CSV import and export of the range inventory.

from uuid import uuid4

from app.services.range_assets_csv import format_addresses, parse_addresses

BASE = "/api/range/assets"


def _csv(tag: str) -> str:
    return (
        "# comment lines are skipped\n"
        "name,kind,zone,role,mgmt_address,addresses,seat_network,status,login_user\n"
        f"core-{tag},switch,core,L3 core,192.0.2.254,"
        f"\"192.0.2.254 vlan 120 WHITECELL; 198.51.100.254 vlan 110 GREY\",,built,dwadmin\n"
        f"fp-{tag}-101,firewall,seat,Seat 101 firewall,203.0.113.75,,192.168.101.0/24,built,\n"
        f"fp-{tag}-111,firewall,seat,Spare,203.0.113.79,,192.168.111.0/24,not_deployed,\n"
    )


def test_addresses_cell_round_trips():
    cell = "192.0.2.254 vlan 120 WHITE CELL; 198.51.100.1"
    parsed = parse_addresses(cell)
    assert parsed == [
        {"address": "192.0.2.254", "vlan": 120, "label": "WHITE CELL"},
        {"address": "198.51.100.1"},
    ]
    assert format_addresses(parsed) == cell


def test_preview_saves_nothing_then_apply_saves(client):
    tag = uuid4().hex[:6]
    res = client.post(f"{BASE}/import", json={"csv": _csv(tag)})
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["applied"] is False
    assert sorted(out["created"]) == sorted([f"core-{tag}", f"fp-{tag}-101", f"fp-{tag}-111"])
    assert client.get(BASE, params={"q": tag}).json() == []

    out = client.post(f"{BASE}/import", json={"csv": _csv(tag), "apply": True}).json()
    assert out["applied"] is True
    rows = {r["name"]: r for r in client.get(BASE, params={"q": tag}).json()}
    assert rows[f"core-{tag}"]["addresses"][0]["vlan"] == 120
    assert rows[f"fp-{tag}-111"]["status"] == "not_deployed"

    # Same file again: nothing changes.
    out = client.post(f"{BASE}/import", json={"csv": _csv(tag), "apply": True}).json()
    assert out["created"] == [] and out["updated"] == []
    assert len(out["unchanged"]) == 3


def test_changed_row_is_an_update(client):
    tag = uuid4().hex[:6]
    client.post(f"{BASE}/import", json={"csv": _csv(tag), "apply": True})
    changed = _csv(tag).replace("Spare,", "Now in use,").replace("not_deployed", "built")
    out = client.post(f"{BASE}/import", json={"csv": changed, "apply": True}).json()
    assert out["updated"] == [f"fp-{tag}-111"]


def test_any_bad_row_blocks_the_whole_import(client):
    tag = uuid4().hex[:6]
    bad = _csv(tag) + f"bad-{tag},firewall,seat,,172.16.11,,,built,\n"
    out = client.post(f"{BASE}/import", json={"csv": bad, "apply": True}).json()
    assert out["applied"] is False
    assert out["errors"][0]["line"] == 6
    assert "172.16.11" in out["errors"][0]["message"]
    assert client.get(BASE, params={"q": tag}).json() == []


def test_a_password_column_is_refused(client):
    res = client.post(f"{BASE}/import", json={"csv": "name,kind,zone,password\nx,vm,grey,y\n"})
    assert res.status_code == 422
    assert "password" in res.text


def test_export_reimports_cleanly(client):
    tag = uuid4().hex[:6]
    client.post(f"{BASE}/import", json={"csv": _csv(tag), "apply": True})
    res = client.get(f"{BASE}/export.csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    out = client.post(f"{BASE}/import", json={"csv": res.text}).json()
    assert out["errors"] == []
    assert out["created"] == [] and out["updated"] == []
