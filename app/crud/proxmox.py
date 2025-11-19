import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.models.base_models import ProxmoxNode
from app.schemas.proxmox import (
    ProxmoxNodeCreate,
    ProxmoxNodeUpdate,
)
from app.core.security import fernet_encrypt, fernet_decrypt


# -----------------------------------------------------------
# LIST NODES
# -----------------------------------------------------------
def get_nodes(db: Session, skip: int = 0, limit: int = 100):
    return db.query(ProxmoxNode).offset(skip).limit(limit).all()


# -----------------------------------------------------------
# GET SINGLE NODE
# -----------------------------------------------------------
def get_node(db: Session, node_id: str) -> ProxmoxNode:
    node = db.query(ProxmoxNode).filter(ProxmoxNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Proxmox node not found")
    return node


# -----------------------------------------------------------
# CREATE NODE
# -----------------------------------------------------------
def create_node(db: Session, data: ProxmoxNodeCreate) -> ProxmoxNode:

    encrypted_pw = fernet_encrypt(data.password)

    db_node = ProxmoxNode(
        name=data.name,
        ip_address=str(data.ip_address),
        api_url=str(data.api_url),
        username=data.username,
        password_encrypted=encrypted_pw,
        status="unknown",
        last_checked=None,
    )

    db.add(db_node)
    db.commit()
    db.refresh(db_node)
    return db_node


# -----------------------------------------------------------
# UPDATE NODE
# -----------------------------------------------------------
def update_node(db: Session, node_id: str, data: ProxmoxNodeUpdate) -> ProxmoxNode:
    node = get_node(db, node_id)

    if data.name is not None:
        node.name = data.name

    if data.ip_address is not None:
        node.ip_address = str(data.ip_address)

    if data.api_url is not None:
        node.api_url = str(data.api_url)

    if data.username is not None:
        node.username = data.username

    if data.password is not None:
        node.password_encrypted = fernet_encrypt(data.password)

    if data.status is not None:
        node.status = data.status

    node.last_checked = datetime.utcnow()

    db.commit()
    db.refresh(node)
    return node


# -----------------------------------------------------------
# DELETE NODE
# -----------------------------------------------------------
def delete_node(db: Session, node_id: str):
    node = get_node(db, node_id)
    db.delete(node)
    db.commit()
