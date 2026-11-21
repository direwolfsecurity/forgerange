# Proxmox nodes are platform infrastructure (no org_id). Only platform admin
# (super_admin) may list, create, change, test or delete them. No other role,
# including an org-scoped admin or an instructor, may touch them.

from uuid import uuid4

import pytest

from app.models.enums import RoleType

from .helpers import NODE_BODY, make_org, make_user


def test_super_admin_full_lifecycle(client):
    # The autouse override_auth is a super_admin.
    res = client.post("/api/proxmox", json=NODE_BODY)
    assert res.status_code == 201, res.text
    node_id = res.json()["id"]
    assert "password" not in res.json()
    assert "password_encrypted" not in res.json()

    assert client.get("/api/proxmox").status_code == 200
    assert client.get(f"/api/proxmox/{node_id}").status_code == 200

    res = client.put(f"/api/proxmox/{node_id}", json={"name": "renamed"})
    assert res.status_code == 200, res.text
    assert res.json()["name"] == "renamed"

    assert client.delete(f"/api/proxmox/{node_id}").status_code == 200


@pytest.mark.parametrize(
    "role",
    [RoleType.admin, RoleType.instructor, RoleType.player, RoleType.observer],
)
def test_other_roles_are_refused_everywhere(role, auth_as, db, client):
    org = make_org(db)
    db.commit()
    auth_as(make_user(role, org_id=org.id))

    nid = uuid4()
    calls = [
        client.get("/api/proxmox"),
        client.get(f"/api/proxmox/{nid}"),
        client.post("/api/proxmox", json=NODE_BODY),
        client.put(f"/api/proxmox/{nid}", json={"name": "x"}),
        client.delete(f"/api/proxmox/{nid}"),
        client.post(f"/api/proxmox/{nid}/test"),
    ]
    for res in calls:
        assert res.status_code == 403, (role, res.request.method, res.url, res.text)


def test_cannot_delete_a_node_that_is_still_referenced(client, db):
    from sqlalchemy import text

    res = client.post("/api/proxmox", json=NODE_BODY)
    node_id = res.json()["id"]
    db.execute(
        text(
            "INSERT INTO forgerange.network_bridges (proxmox_node_id, name, state)"
            " VALUES (:n, 'vmbr_test', 'available')"
        ),
        {"n": node_id},
    )
    db.flush()

    res = client.delete(f"/api/proxmox/{node_id}")
    assert res.status_code == 409, res.text
    assert "1 bridges" in res.json()["detail"]
