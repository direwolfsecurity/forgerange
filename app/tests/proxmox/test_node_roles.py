"""Every Proxmox server says what it is for (migration 027): practice,
infrastructure, red or blue. practice_labs follows the role."""

from app.models import ProxmoxNode

from .helpers import NODE_BODY


def test_the_role_is_saved_and_practice_labs_follows_it(client, db):
    blue = client.post("/api/proxmox", json=dict(NODE_BODY, role="blue"))
    assert blue.status_code == 201, blue.text
    assert blue.json()["role"] == "blue" and blue.json()["practice_labs"] is False

    practice = client.post("/api/proxmox", json=dict(NODE_BODY, ip_address="192.0.2.77",
                                                     api_url="https://192.0.2.77:8006/api2/json",
                                                     role="practice", practice_labs=False))
    assert practice.json()["role"] == "practice" and practice.json()["practice_labs"] is True

    # Moving a server to another role turns practice labs off.
    r = client.put(f"/api/proxmox/{practice.json()['id']}", json={"role": "infrastructure"})
    assert r.json()["role"] == "infrastructure" and r.json()["practice_labs"] is False


def test_an_older_client_that_only_sends_practice_labs_moves_the_role(client, db):
    node = client.post("/api/proxmox", json=dict(NODE_BODY, practice_labs=True)).json()
    assert node["role"] == "practice"
    plain = client.post("/api/proxmox", json=dict(NODE_BODY, ip_address="192.0.2.78",
                                                  api_url="https://192.0.2.78:8006/api2/json")).json()
    assert plain["role"] == "infrastructure"

    r = client.put(f"/api/proxmox/{node['id']}", json={"practice_labs": False}).json()
    assert r["role"] == "infrastructure"
    r = client.put(f"/api/proxmox/{plain['id']}", json={"practice_labs": True}).json()
    assert r["role"] == "practice"
    # A red server that is edited without a role keeps it.
    red = client.post("/api/proxmox", json=dict(NODE_BODY, ip_address="192.0.2.79",
                                                api_url="https://192.0.2.79:8006/api2/json", role="red")).json()
    r = client.put(f"/api/proxmox/{red['id']}", json={"practice_labs": False, "name": "red-1"}).json()
    assert r["role"] == "red"
    assert db.get(ProxmoxNode, red["id"]).role == "red"


def test_an_unknown_role_is_refused(client):
    assert client.post("/api/proxmox", json=dict(NODE_BODY, role="purple")).status_code == 422
