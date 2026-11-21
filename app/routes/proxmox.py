# app/routes/proxmox.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProxmoxNode
from app.schemas.proxmox import (
    ProxmoxNodeOut,
    ProxmoxNodeCreate,
    ProxmoxNodeUpdate,
)
from app.core.security import get_current_user, fernet_encrypt, fernet_decrypt
from app.core.policies import assert_platform_admin

import requests
from datetime import datetime

router = APIRouter(
    prefix="/api/proxmox",
    tags=["Proxmox"],
)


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
@router.post("", response_model=ProxmoxNodeOut, status_code=201, dependencies=[Depends(_platform_admin)])
def create_node(data: ProxmoxNodeCreate, db: Session = Depends(get_db)):

    encrypted_pw = fernet_encrypt(data.password)

    node = ProxmoxNode(
        name=data.name,
        ip_address=str(data.ip_address),   # <-- FIXED
        api_url=str(data.api_url),         # <-- FIXED
        username=data.username,
        password_encrypted=encrypted_pw,
        status="unknown",
        max_concurrent_sessions=data.max_concurrent_sessions,
    )

    db.add(node)
    db.commit()
    db.refresh(node)
    return node


# =======================================================
# UPDATE NODE  (FIXED: STRINGIFY URL + IP)
# =======================================================
@router.put("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(_platform_admin)])
def update_node(node_id: str, data: ProxmoxNodeUpdate, db: Session = Depends(get_db)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    update_data = data.dict(exclude_unset=True)

    # Encrypt password if updated
    if "password" in update_data:
        update_data["password_encrypted"] = fernet_encrypt(update_data.pop("password"))

    # FIX: Convert IPvAnyAddress and AnyHttpUrl → strings
    if "ip_address" in update_data:
        update_data["ip_address"] = str(update_data["ip_address"])

    if "api_url" in update_data:
        update_data["api_url"] = str(update_data["api_url"])

    # Apply updates
    for key, value in update_data.items():
        setattr(node, key, value)

    db.commit()
    db.refresh(node)
    return node


# =======================================================
# DELETE NODE
# =======================================================
@router.delete("/{node_id}", dependencies=[Depends(_platform_admin)])
def delete_node(node_id: str, db: Session = Depends(get_db)):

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

    db.delete(node)
    db.commit()
    return {"detail": "Deleted"}


# =======================================================
# TEST CONNECTION
# =======================================================
@router.post("/{node_id}/test", dependencies=[Depends(_platform_admin)])
def test_node_connection(node_id: str, db: Session = Depends(get_db)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    # Attempt to decrypt password
    try:
        password = fernet_decrypt(node.password_encrypted)
    except Exception:
        node.status = "decrypt_failed"
        node.last_checked = datetime.utcnow()
        db.commit()
        raise HTTPException(status_code=500, detail="Failed to decrypt password")

    # Build Proxmox login URL
    url = f"{node.api_url}/access/ticket"
    payload = {"username": node.username, "password": password}

    try:
        response = requests.post(url, data=payload, verify=False, timeout=5)
    except Exception as e:
        node.status = "unreachable"
        node.last_checked = datetime.utcnow()
        db.commit()
        raise HTTPException(status_code=503, detail=f"Connection failed: {e}")

    if response.status_code != 200:
        node.status = "auth_failed"
        node.last_checked = datetime.utcnow()
        db.commit()
        raise HTTPException(status_code=401, detail="Authentication failed")

    # Success
    node.status = "online"
    node.last_checked = datetime.utcnow()
    db.commit()

    return {"detail": "Connection OK", "status": "online"}
