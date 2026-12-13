# app/routes/proxmox.py

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services import range_feed
from app.services.range_autoadd import record_proxmox_server
from app.db import get_db
from app.models import ProxmoxNode
from app.schemas.proxmox import (
    ProxmoxNodeOut,
    ProxmoxNodeCreate,
    ProxmoxNodeUpdate,
    PracticeSettings,
)
from app.core.security import get_current_user, fernet_encrypt
from runtime.proxmox_client import clean_token_secret, is_api_token_id
from app.core.policies import assert_platform_admin
from pydantic import BaseModel

from datetime import datetime

from runtime.node_health import check_node
from runtime.proxmox_tls import fetch_fingerprint, host_port, normalize_fingerprint

from app.services.operations.admin_log import log_admin

ROLE_WORDS = {"practice": "a practice server", "infrastructure": "an infrastructure server",
              "red": "a red player server", "blue": "a blue player server"}

router = APIRouter(
    prefix="/api/proxmox",
    tags=["Proxmox"],
)


def make_proxmox_client(node_id: str):
    """Seam for tests. Constructing the client logs in: the one login path."""
    from runtime.proxmox_client import ProxmoxClient

    return ProxmoxClient(node_id)


def fetch_presented_fingerprint(api_url: str) -> str:
    """Seam for tests: the certificate the node presents right now."""
    host, port = host_port(api_url)
    return fetch_fingerprint(host, port)


def _platform_admin(user=Depends(get_current_user)):
    """Nodes are platform infrastructure with no org: super_admin only."""
    assert_platform_admin(user)
    return user



# =======================================================
# LIST NODES
# =======================================================
@router.get("", response_model=list[ProxmoxNodeOut], dependencies=[Depends(_platform_admin)])
def list_nodes(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    nodes = (
        db.query(ProxmoxNode)
        .order_by(ProxmoxNode.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return nodes


# =======================================================
# GET SINGLE NODE
# =======================================================
@router.get("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(_platform_admin)])
def get_node(node_id: str, db: Session = Depends(get_db)):
    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")
    return node


# =======================================================
# CREATE NODE  (FIXED: FORCE STRING CONVERSION)
# =======================================================
_TOKEN_SECRET = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _stored_secret(username: str, password: str) -> str:
    """With an API token id as the username, the password is the token's
    secret: drop what a copy from a terminal table brings along, and refuse
    anything that is not shaped like a Proxmox token secret."""
    if not is_api_token_id(username):
        return password
    secret = clean_token_secret(password)
    if not _TOKEN_SECRET.match(secret):
        raise HTTPException(
            status_code=422,
            detail="That does not look like an API token secret (it looks like "
                   "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx). Copy just the secret line that setup.sh showed.",
        )
    return secret


@router.post("", response_model=ProxmoxNodeOut, status_code=201)
def create_node(data: ProxmoxNodeCreate, db: Session = Depends(get_db), user=Depends(_platform_admin)):

    encrypted_pw = fernet_encrypt(_stored_secret(data.username, data.password))
    role = data.role or ("practice" if data.practice_labs else "infrastructure")

    node = ProxmoxNode(
        name=data.name,
        ip_address=str(data.ip_address),   # <-- FIXED
        api_url=str(data.api_url),         # <-- FIXED
        username=data.username,
        password_encrypted=encrypted_pw,
        status="unknown",
        max_concurrent_sessions=data.max_concurrent_sessions,
        **{**data.model_dump(include=set(PracticeSettings.model_fields)), "practice_labs": role == "practice"},
        role=role,
    )

    db.add(node)
    db.flush()
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.add", server=node.name,
              target=node.ip_address, detail=f"Added as {ROLE_WORDS.get(role, role)}")
    # Into the Range inventory too: ForgeRange keeps the one device list.
    record_proxmox_server(db, node)
    db.commit()
    db.refresh(node)
    range_feed.send_soon(getattr(user, "username", None) or "forgerange")
    return node


# =======================================================
# UPDATE NODE  (FIXED: STRINGIFY URL + IP)
# =======================================================
@router.put("/{node_id}", response_model=ProxmoxNodeOut)
def update_node(node_id: str, data: ProxmoxNodeUpdate, db: Session = Depends(get_db),
                user=Depends(_platform_admin)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    update_data = data.dict(exclude_unset=True)

    # Encrypt password if updated
    if "password" in update_data:
        username = update_data.get("username", node.username)
        update_data["password_encrypted"] = fernet_encrypt(_stored_secret(username, update_data.pop("password")))

    # FIX: Convert IPvAnyAddress and AnyHttpUrl → strings
    if "ip_address" in update_data:
        update_data["ip_address"] = str(update_data["ip_address"])

    if "api_url" in update_data:
        update_data["api_url"] = str(update_data["api_url"])

    # The role decides practice_labs; an older client that only sends practice_labs moves the role.
    if "role" in update_data:
        if update_data["role"] is None:
            update_data.pop("role")
        else:
            update_data["practice_labs"] = update_data["role"] == "practice"
    elif update_data.get("practice_labs") is True:
        update_data["role"] = "practice"
    elif update_data.get("practice_labs") is False and node.role == "practice":
        update_data["role"] = "infrastructure"

    first = update_data.get("practice_bridge_first", node.practice_bridge_first)
    count = update_data.get("practice_bridge_count", node.practice_bridge_count)
    if first + count > 10000:
        raise HTTPException(status_code=422, detail="Practice bridges must stay below vmbr10000")

    # Apply updates
    changed = sorted(k for k, v in update_data.items() if getattr(node, k, None) != v)
    for key, value in update_data.items():
        setattr(node, key, value)

    shown = [("login secret" if k == "password_encrypted" else k.replace("_", " ")) for k in changed]
    log_admin(db, actor_id=getattr(user, "id", None), kind="server.edit", server=node.name,
              target=node.ip_address, detail=("Changed " + ", ".join(shown)) if shown else "Saved, nothing changed")
    db.commit()
    db.refresh(node)
    return node


# =======================================================
# DELETE NODE
# =======================================================
@router.delete("/{node_id}")
def delete_node(node_id: str, db: Session = Depends(get_db), user=Depends(_platform_admin)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    in_use = db.execute(
        text("""
            SELECT
              (SELECT count(*) FROM forgerange.proxmox_vms WHERE node_id = :n) AS vms,
              (SELECT count(*) FROM forgerange.network_bridges WHERE proxmox_node_id = :n) AS bridges,
              (SELECT count(*) FROM forgerange.experience_sessions WHERE proxmox_node_id = :n) AS sessions
        """),
        {"n": node.id},
    ).one()
    if any(in_use):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Node is still referenced: {in_use.vms} VMs, "
                f"{in_use.bridges} bridges, {in_use.sessions} sessions. "
                "Remove those first."
            ),
        )

    log_admin(db, actor_id=getattr(user, "id", None), kind="server.remove", server=node.name,
              target=node.ip_address, detail="Removed from ForgeRange (nothing changed on the server)")
    db.delete(node)
    db.commit()
    return {"detail": "Deleted"}


# =======================================================
# TEST CONNECTION
# =======================================================
# Logs in through ProxmoxClient (the only login implementation, which pins the
# node's certificate when one is stored) and also reports the certificate the
# node presents, so an unpinned node can be pinned after the admin compares
# it with what the Proxmox UI shows.
@router.post("/{node_id}/test", dependencies=[Depends(_platform_admin)])
def test_node_connection(node_id: str, db: Session = Depends(get_db)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    # Same code the background loop runs (runtime/node_health.py).
    result = check_node(
        db, node, make_client=make_proxmox_client, fetch_fp=fetch_presented_fingerprint
    )
    if result.http_status != 200:
        raise HTTPException(status_code=result.http_status, detail=result.detail)

    return {
        "detail": result.detail,
        "status": result.status,
        "pinned": result.pinned,
        "observed_fingerprint": result.observed_fingerprint,
    }


# =======================================================
# CERTIFICATE PINNING
# =======================================================
class TrustCertificateIn(BaseModel):
    fingerprint: str


@router.post("/{node_id}/trust-certificate", dependencies=[Depends(_platform_admin)])
def trust_certificate(
    node_id: str, body: TrustCertificateIn, db: Session = Depends(get_db)
):
    """Pin the certificate the admin has confirmed.

    The client sends the fingerprint it showed the admin. The server reads
    what the node presents now and refuses unless it is the same, so a
    certificate swapped in between looking and clicking is never pinned.
    This is trust-on-first-use: the admin's comparison against the Proxmox UI
    is what makes it safe.
    """
    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    try:
        confirmed = normalize_fingerprint(body.fingerprint)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    try:
        presented = fetch_presented_fingerprint(node.api_url)
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Could not read the node's certificate: {e}"
        )

    if presented != confirmed:
        raise HTTPException(
            status_code=409,
            detail="The node now presents a different certificate than the one "
            "you confirmed. Test the connection again and re-check it.",
        )

    node.tls_fingerprint = confirmed
    db.commit()
    return {"detail": "Certificate pinned", "tls_fingerprint": confirmed}


@router.delete("/{node_id}/trust-certificate", dependencies=[Depends(_platform_admin)])
def forget_certificate(node_id: str, db: Session = Depends(get_db)):
    """Remove the pin. The node goes back to unverified connections."""
    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")
    node.tls_fingerprint = None
    db.commit()
    return {"detail": "Certificate pin removed"}
