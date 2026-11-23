# Pinning a node's certificate through the API: Test connection reports what
# the node presents; Trust stores it only if the node still presents exactly
# what the admin confirmed. Proxmox and the network are faked.
#
# The DB-backed tests need migration 011 applied.

from uuid import uuid4

import pytest

from app.models.enums import RoleType
from app.routes import proxmox as routes
from runtime.proxmox_client import (
    ProxmoxDecryptFailed,
    ProxmoxAuthFailed,
    ProxmoxTLSMismatch,
    ProxmoxUnreachable,
)

from .helpers import make_node, make_org, make_user

FP_A = ":".join(["AA"] * 32)
FP_B = ":".join(["BB"] * 32)


def _node(client, db):
    node = make_node(db)
    db.execute(
        __import__("sqlalchemy").text(
            "UPDATE forgerange.proxmox_nodes SET password_encrypted = 'x' WHERE id = :n"
        ),
        {"n": node},
    )
    return node


@pytest.fixture
def fake(monkeypatch):
    """Control what the node presents and whether login works."""
    state = {"presented": FP_A, "login": None}

    def fetch(api_url):
        if isinstance(state["presented"], Exception):
            raise state["presented"]
        return state["presented"]

    def make_client(node_id):
        if state["login"]:
            raise state["login"]
        return object()

    monkeypatch.setattr(routes, "fetch_presented_fingerprint", fetch)
    monkeypatch.setattr(routes, "make_proxmox_client", make_client)
    return state


def _status(db, node):
    return db.execute(
        __import__("sqlalchemy").text(
            "SELECT status, tls_fingerprint FROM forgerange.proxmox_nodes WHERE id = :n"
        ),
        {"n": node},
    ).one()


# --- test connection -----------------------------------------------------------

def test_connection_ok_reports_unpinned_and_what_is_presented(client, db, fake):
    node = _node(client, db)
    res = client.post(f"/api/proxmox/{node}/test")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "online"
    assert body["pinned"] is False
    assert body["observed_fingerprint"] == FP_A
    assert _status(db, node).status == "online"


@pytest.mark.parametrize(
    "error, code, status",
    [
        (ProxmoxUnreachable("no route"), 503, "unreachable"),
        (ProxmoxAuthFailed("nope"), 401, "auth_failed"),
        (ProxmoxTLSMismatch("changed"), 502, "tls_mismatch"),
        (ProxmoxDecryptFailed("bad key"), 500, "decrypt_failed"),
    ],
)
def test_connection_failures_map_to_status_and_are_recorded(
    client, db, fake, error, code, status
):
    node = _node(client, db)
    fake["login"] = error
    res = client.post(f"/api/proxmox/{node}/test")
    assert res.status_code == code, res.text
    assert _status(db, node).status == status


# --- trust / forget ------------------------------------------------------------

def test_trust_pins_when_the_node_still_presents_what_was_confirmed(client, db, fake):
    node = _node(client, db)
    res = client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_A})
    assert res.status_code == 200, res.text
    assert _status(db, node).tls_fingerprint == FP_A
    listed = {n["id"]: n for n in client.get("/api/proxmox").json()}
    assert listed[str(node)]["tls_fingerprint"] == FP_A


def test_trust_accepts_a_fingerprint_typed_without_colons(client, db, fake):
    node = _node(client, db)
    res = client.post(
        f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": "aa" * 32}
    )
    assert res.status_code == 200, res.text
    assert _status(db, node).tls_fingerprint == FP_A


def test_trust_is_refused_if_the_node_now_presents_something_else(client, db, fake):
    node = _node(client, db)
    fake["presented"] = FP_B  # swapped between the admin looking and clicking
    res = client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_A})
    assert res.status_code == 409, res.text
    assert _status(db, node).tls_fingerprint is None


def test_trust_rejects_a_malformed_fingerprint(client, db, fake):
    node = _node(client, db)
    res = client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": "nope"})
    assert res.status_code == 422, res.text


def test_trust_when_the_node_cannot_be_read_is_502(client, db, fake):
    node = _node(client, db)
    fake["presented"] = OSError("connection refused")
    res = client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_A})
    assert res.status_code == 502, res.text


def test_a_changed_certificate_can_be_pinned_again(client, db, fake):
    node = _node(client, db)
    client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_A})
    fake["presented"] = FP_B  # certificate renewed on the server
    res = client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_B})
    assert res.status_code == 200, res.text
    assert _status(db, node).tls_fingerprint == FP_B


def test_forgetting_the_pin_returns_to_unpinned(client, db, fake):
    node = _node(client, db)
    client.post(f"/api/proxmox/{node}/trust-certificate", json={"fingerprint": FP_A})
    assert client.delete(f"/api/proxmox/{node}/trust-certificate").status_code == 200
    assert _status(db, node).tls_fingerprint is None


def test_unknown_node_is_404(client, fake):
    nid = uuid4()
    assert client.post(f"/api/proxmox/{nid}/trust-certificate",
                       json={"fingerprint": FP_A}).status_code == 404
    assert client.delete(f"/api/proxmox/{nid}/trust-certificate").status_code == 404


@pytest.mark.parametrize("role", [RoleType.admin, RoleType.instructor, RoleType.player])
def test_other_roles_cannot_pin(role, auth_as, db, client, fake):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    nid = uuid4()
    assert client.post(f"/api/proxmox/{nid}/trust-certificate",
                       json={"fingerprint": FP_A}).status_code == 403
    assert client.delete(f"/api/proxmox/{nid}/trust-certificate").status_code == 403
