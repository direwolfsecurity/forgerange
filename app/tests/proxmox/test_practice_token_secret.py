"""A practice server's API token secret: border characters a copy from the
terminal brings along are dropped, and a value that is not a token secret is refused."""

from app.core.security import fernet_decrypt
from app.models import ProxmoxNode

from .helpers import NODE_BODY

SECRET = "0f1e2d3c-1111-2222-3333-444455556666"


def practice_body(password):
    body = dict(NODE_BODY, username="forgerange@pve!practice", password=password, practice_labs=True)
    return body


def stored(db, node_id):
    return fernet_decrypt(db.get(ProxmoxNode, node_id).password_encrypted)


def test_a_secret_copied_from_the_table_is_cleaned(client, db):
    res = client.post("/api/proxmox", json=practice_body(f"│ {SECRET} │"))
    assert res.status_code == 201, res.text
    assert stored(db, res.json()["id"]) == SECRET


def test_something_that_is_not_a_secret_is_refused(client):
    res = client.post("/api/proxmox", json=practice_body("hunter2"))
    assert res.status_code == 422
    assert "token secret" in res.json()["detail"]


def test_an_update_cleans_too_and_a_password_login_is_left_alone(client, db):
    node_id = client.post("/api/proxmox", json=practice_body(SECRET)).json()["id"]
    assert client.put(f"/api/proxmox/{node_id}", json={"password": f"| {SECRET} |"}).status_code == 200
    assert stored(db, node_id) == SECRET
    plain = client.post("/api/proxmox", json=dict(NODE_BODY, password=" spaces kept ")).json()["id"]
    assert stored(db, plain) == " spaces kept "
