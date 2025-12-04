# app/routes/proxmox.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProxmoxNode
from app.schemas.proxmox import (
    ProxmoxNodeOut,
    ProxmoxNodeCreate,
    ProxmoxNodeUpdate,
)
from app.core.security import get_current_admin, fernet_encrypt, fernet_decrypt

import requests
from datetime import datetime

router = APIRouter(
    prefix="/api/proxmox",
    tags=["Proxmox"],
)



# =======================================================
# LIST NODES
# =======================================================
@router.get("", response_model=list[ProxmoxNodeOut], dependencies=[Depends(get_current_admin)])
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
@router.get("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(get_current_admin)])
def get_node(node_id: str, db: Session = Depends(get_db)):
    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")
    return node


# =======================================================
# CREATE NODE  (FIXED: FORCE STRING CONVERSION)
# =======================================================
@router.post("", response_model=ProxmoxNodeOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_node(data: ProxmoxNodeCreate, db: Session = Depends(get_db)):

    encrypted_pw = fernet_encrypt(data.password)

    node = ProxmoxNode(
        name=data.name,
        ip_address=str(data.ip_address),   # <-- FIXED
        api_url=str(data.api_url),         # <-- FIXED
        username=data.username,
        password_encrypted=encrypted_pw,
        status="unknown",
    )

    db.add(node)
    db.commit()
    db.refresh(node)
    return node


# =======================================================
# UPDATE NODE  (FIXED: STRINGIFY URL + IP)
# =======================================================
@router.put("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(get_current_admin)])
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
@router.delete("/{node_id}", dependencies=[Depends(get_current_admin)])
def delete_node(node_id: str, db: Session = Depends(get_db)):

    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    db.delete(node)
    db.commit()
    return {"detail": "Deleted"}


# =======================================================
# TEST CONNECTION
# =======================================================
@router.post("/{node_id}/test", dependencies=[Depends(get_current_admin)])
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
