from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import RoleType
from app.models.organization import Organization

# Documentation addresses (RFC 5737), never real range addresses.
CORE = {
    "name": "core-test",
    "kind": "switch",
    "zone": "core",
    "role": "L3 core switch",
    "platform": "Catalyst 3750",
    "mgmt_address": "192.0.2.254",
    "addresses": [
        {"address": "192.0.2.254", "vlan": 120, "label": "WHITECELL"},
        {"address": "198.51.100.254", "vlan": 110, "label": "GREY"},
    ],
    "login_user": "dwadmin",
    "ssh_alias": "core",
    "status": "built",
    "oxidized_name": "core",
}


def make_user(role: RoleType, org_id=None) -> SimpleNamespace:
    return SimpleNamespace(id=uuid4(), role=role, org_id=org_id)


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def unique(body: dict) -> dict:
    """A copy of body with a name no other test uses."""
    out = dict(body)
    out["name"] = f"{body['name']}-{uuid4().hex[:6]}"
    return out
