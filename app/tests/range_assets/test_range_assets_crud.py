# /api/range/assets: the range inventory. Platform admin only, and it must
# never take a password.

import pytest

from app.models.enums import RoleType

from .helpers import CORE, make_org, make_user, unique

BASE = "/api/range/assets"


def test_create_read_update_delete(client):
    body = unique(CORE)
    res = client.post(BASE, json=body)
    assert res.status_code == 201, res.text
    asset = res.json()
    assert asset["mgmt_address"] == "192.0.2.254"
    assert asset["addresses"][1] == {"address": "198.51.100.254", "prefix": None, "vlan": 110, "label": "GREY"}

    got = client.get(f"{BASE}/{asset['id']}").json()
    assert got["name"] == body["name"]

    res = client.put(f"{BASE}/{asset['id']}", json={"status": "verified", "notes": "checked"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "verified"
    assert res.json()["role"] == "L3 core switch"  # untouched fields stay

    assert client.delete(f"{BASE}/{asset['id']}").status_code == 204
    assert client.get(f"{BASE}/{asset['id']}").status_code == 404


def test_list_filters_and_sorts_seats_naturally(client):
    tag = unique({"name": "x"})["name"][2:]
    for seat in (110, 9, 101):
        res = client.post(BASE, json={
            "name": f"fp{tag}-{seat}", "kind": "firewall", "zone": "seat",
            "seat_network": f"192.168.{seat}.0/24", "status": "built",
        })
        assert res.status_code == 201, res.text
    rows = client.get(BASE, params={"zone": "seat", "q": f"fp{tag}"}).json()
    assert [r["name"] for r in rows] == [f"fp{tag}-9", f"fp{tag}-101", f"fp{tag}-110"]
    assert rows[0]["seat_network"] == "192.168.9.0/24"


def test_duplicate_name_is_409(client):
    body = unique(CORE)
    assert client.post(BASE, json=body).status_code == 201
    assert client.post(BASE, json=body).status_code == 409


def test_password_field_is_refused(client):
    body = unique(CORE) | {"password": "hunter2"}
    res = client.post(BASE, json=body)
    assert res.status_code == 422
    assert "password" in res.text


@pytest.mark.parametrize("notes", [
    "password: hunter2",
    "enable secret 5 $1$abcd$efghijklmnop",
    "api_key=abc123",
    "token: deadbeef",
])
def test_text_that_looks_like_a_secret_is_refused(client, notes):
    res = client.post(BASE, json=unique(CORE) | {"notes": notes})
    assert res.status_code == 422, notes
    assert "password manager" in res.text


def test_plain_notes_mentioning_passwords_are_fine(client):
    body = unique(CORE) | {"notes": "Password is in the password manager."}
    assert client.post(BASE, json=body).status_code == 201


@pytest.mark.parametrize("field,value", [
    ("mgmt_address", "172.16.11"),
    ("seat_network", "192.168.101.5/24"),
    ("kind", "toaster"),
    ("zone", "blue"),
    ("name", "has spaces"),
])
def test_bad_values_are_refused(client, field, value):
    assert client.post(BASE, json=unique(CORE) | {field: value}).status_code == 422


@pytest.mark.parametrize("role", [RoleType.admin, RoleType.instructor, RoleType.player])
def test_other_roles_are_refused(role, auth_as, db, client):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    assert client.get(BASE).status_code == 403
    assert client.post(BASE, json=unique(CORE)).status_code == 403
    assert client.post(f"{BASE}/import", json={"csv": "name,kind,zone\n"}).status_code == 403
