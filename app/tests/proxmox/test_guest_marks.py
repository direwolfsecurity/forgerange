# Marking Proxmox guests as platform / development. A marked guest is
# protected (the runtime refuses to stop or destroy it) and is not eligible to
# be offered as a target or experience VM. Proxmox is faked; no network.
#
# The DB-backed tests need migration 009 applied to the database.

from uuid import uuid4

import pytest

from app.models.enums import RoleType
from app.services.guest_marks import eligible_for_sessions, is_protected

from .helpers import make_node, make_org, make_user
from .test_proxmox_live import RESOURCES


# --- pure rules (no DB) ----------------------------------------------------

def test_unmarked_is_not_protected_and_is_eligible():
    assert is_protected(None) is False
    assert eligible_for_sessions(None) is True


@pytest.mark.parametrize("purpose", ["platform", "development", "city"])
def test_marked_is_protected_and_not_eligible(purpose):
    assert is_protected(purpose) is True
    assert eligible_for_sessions(purpose) is False


# --- routes (need 009) -----------------------------------------------------

@pytest.fixture
def live(monkeypatch):
    from app.routes import infrastructure

    class C:
        def list_guests(self):
            return RESOURCES

    monkeypatch.setattr(infrastructure, "make_proxmox_client", lambda node_id: C())


def _mark(client, node, vmid, **body):
    return client.put(f"/api/infrastructure/nodes/{node}/guests/{vmid}/mark", json=body)


def test_marking_a_guest_shows_up_in_the_live_inventory(client, db, live):
    node = make_node(db)
    res = _mark(client, node, 104, purpose="development", group_name="Bloodhound lab",
                note="AD test domain")
    assert res.status_code == 200, res.text

    body = client.get(f"/api/infrastructure/nodes/{node}/live").json()
    g = {x["vmid"]: x for x in body["guests"]}
    assert g[104]["mark"]["purpose"] == "development"
    assert g[104]["mark"]["group_name"] == "Bloodhound lab"
    assert g[104]["eligible"] is False
    assert g[300]["mark"] is None and g[300]["eligible"] is True


def test_a_guest_can_be_marked_city(client, db, live):
    # Assets that run the cyber city (e.g. the MQTT broker). Needs migration 010.
    node = make_node(db)
    res = _mark(client, node, 104, purpose="city", group_name="MQTT")
    assert res.status_code == 200, res.text
    g = {x["vmid"]: x for x in client.get(f"/api/infrastructure/nodes/{node}/live").json()["guests"]}
    assert g[104]["mark"]["purpose"] == "city"
    assert g[104]["eligible"] is False


def test_remarking_updates_and_unmarking_clears(client, db, live):
    node = make_node(db)
    assert _mark(client, node, 104, purpose="development").status_code == 200
    assert _mark(client, node, 104, purpose="platform").status_code == 200
    g = {x["vmid"]: x for x in client.get(f"/api/infrastructure/nodes/{node}/live").json()["guests"]}
    assert g[104]["mark"]["purpose"] == "platform"

    res = client.delete(f"/api/infrastructure/nodes/{node}/guests/104/mark")
    assert res.status_code == 200, res.text
    g = {x["vmid"]: x for x in client.get(f"/api/infrastructure/nodes/{node}/live").json()["guests"]}
    assert g[104]["mark"] is None and g[104]["eligible"] is True


def test_a_reused_id_with_a_new_name_is_flagged(client, db, live, monkeypatch):
    node = make_node(db)
    _mark(client, node, 104, purpose="platform")
    from app.routes import infrastructure

    renamed = [dict(r, name="something-else") if r.get("vmid") == 104 else r for r in RESOURCES]

    class C:
        def list_guests(self):
            return renamed

    monkeypatch.setattr(infrastructure, "make_proxmox_client", lambda node_id: C())
    g = {x["vmid"]: x for x in client.get(f"/api/infrastructure/nodes/{node}/live").json()["guests"]}
    # Still protected (keyed on id), but the UI is told the name changed.
    assert g[104]["mark"]["purpose"] == "platform"
    assert g[104]["mark"]["name_changed"] is True


def test_invalid_purpose_is_rejected(client, db, live):
    node = make_node(db)
    assert _mark(client, node, 104, purpose="whatever").status_code == 422


def test_cannot_mark_a_vmid_that_is_not_on_the_server(client, db, live):
    node = make_node(db)
    assert _mark(client, node, 99999, purpose="platform").status_code == 404


def test_unknown_node_is_404(client, live):
    assert _mark(client, uuid4(), 104, purpose="platform").status_code == 404


@pytest.mark.parametrize("role", [RoleType.admin, RoleType.instructor, RoleType.player])
def test_other_roles_cannot_mark(role, auth_as, db, client, live):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))
    assert _mark(client, uuid4(), 104, purpose="platform").status_code == 403
    assert client.delete(
        f"/api/infrastructure/nodes/{uuid4()}/guests/104/mark"
    ).status_code == 403
