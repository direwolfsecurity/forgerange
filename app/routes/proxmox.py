from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas.proxmox import (
    ProxmoxNodeOut,
    ProxmoxNodeCreate,
    ProxmoxNodeUpdate,
)
from app.crud import proxmox as proxmox_crud
from app.core.security import get_current_admin, fernet_decrypt

import requests
from datetime import datetime

router = APIRouter(tags=["Proxmox"])


# ---------------------------------------------------
# LIST
# ---------------------------------------------------
@router.get("/", response_model=list[ProxmoxNodeOut], dependencies=[Depends(get_current_admin)])
def list_nodes(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return proxmox_crud.get_nodes(db, skip, limit)


# ---------------------------------------------------
# READ SINGLE
# ---------------------------------------------------
@router.get("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(get_current_admin)])
def get_node(node_id: str, db: Session = Depends(get_db)):
    return proxmox_crud.get_node(db, node_id)


# ---------------------------------------------------
# CREATE
# ---------------------------------------------------
@router.post("/", response_model=ProxmoxNodeOut, status_code=201, dependencies=[Depends(get_current_admin)])
def create_node(data: ProxmoxNodeCreate, db: Session = Depends(get_db)):
    return proxmox_crud.create_node(db, data)


# ---------------------------------------------------
# UPDATE
# ---------------------------------------------------
@router.put("/{node_id}", response_model=ProxmoxNodeOut, dependencies=[Depends(get_current_admin)])
def update_node(node_id: str, data: ProxmoxNodeUpdate, db: Session = Depends(get_db)):
    return proxmox_crud.update_node(db, node_id, data)


# ---------------------------------------------------
# DELETE
# ---------------------------------------------------
@router.delete("/{node_id}", dependencies=[Depends(get_current_admin)])
def delete_node(node_id: str, db: Session = Depends(get_db)):
    proxmox_crud.delete_node(db, node_id)
    return {"detail": "Deleted"}


# ---------------------------------------------------
# TEST CONNECTION
# ---------------------------------------------------
@router.post("/{node_id}/test", dependencies=[Depends(get_current_admin)])
def test_node_connection(node_id: str, db: Session = Depends(get_db)):

    node = proxmox_crud.get_node(db, node_id)

    # Decrypt stored password
    try:
        password = fernet_decrypt(node.password_encrypted)
    except Exception:
        raise HTTPException(status_code=500, detail="Failed to decrypt password")

    # Build Proxmox login request
    url = f"{node.api_url}/access/ticket"
    payload = {
        "username": node.username,
        "password": password
    }

    try:
        response = requests.post(url, data=payload, verify=False, timeout=5)
    except Exception as e:
        proxmox_crud.update_node(db, node_id, ProxmoxNodeUpdate(status="unreachable"))
        raise HTTPException(status_code=503, detail=f"Connection failed: {e}")

    if response.status_code != 200:
        proxmox_crud.update_node(db, node_id, ProxmoxNodeUpdate(status="auth_failed"))
        raise HTTPException(status_code=401, detail="Authentication failed")

    # Success
    proxmox_crud.update_node(
        db,
        node_id,
        ProxmoxNodeUpdate(status="online", last_checked=datetime.utcnow())
    )

    return {"detail": "Connection OK", "status": "online"}
