# app/routes/infrastructure.py
#
# Inventory of what the runtime has recorded against the Proxmox nodes:
# provisioned VMs (proxmox_vms) and the network bridge pool. Platform admin
# only; no org owns any of it.
#
# These are DATABASE records. Culling a VM or releasing a bridge here never
# calls Proxmox: it cannot destroy a VM on the server.

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db

router = APIRouter(prefix="/api/infrastructure", tags=["Infrastructure"])

# Session states that hold VMs and a bridge (capacity counts these too).
ACTIVE_STATES = ("queued", "starting", "running", "stopping")


def _platform_admin(user=Depends(get_current_user)):
    assert_platform_admin(user)
    return user


class VmRecordOut(BaseModel):
    id: UUID
    node_id: UUID
    node_name: str | None
    vm_id: int | None
    ct_id: int | None
    vm_type: str
    name: str | None
    hostname: str | None
    role: str
    power_state: str | None
    is_managed: bool
    ip_addresses: list[str]
    last_seen: str | None
    created_at: str
    allocations: int
    in_use: bool  # an allocation belongs to a session that is still active


class BridgeOut(BaseModel):
    id: UUID
    node_id: UUID
    node_name: str | None
    name: str
    state: str
    allocated_session_id: UUID | None
    session_state: str | None


class InventoryOut(BaseModel):
    vms: list[VmRecordOut]
    bridges: list[BridgeOut]


@router.get("/inventory", response_model=InventoryOut, dependencies=[Depends(_platform_admin)])
def inventory(db: Session = Depends(get_db)):
    vms = db.execute(
        text(
            """
            SELECT v.id, v.node_id, n.name AS node_name, v.vm_id, v.ct_id,
                   v.vm_type, v.name, v.hostname, v.role, v.power_state,
                   v.is_managed,
                   COALESCE(ARRAY(SELECT host(ip) FROM unnest(v.ip_addresses) ip), '{}') AS ip_addresses,
                   v.last_seen::text AS last_seen, v.created_at::text AS created_at,
                   (SELECT count(*) FROM forgerange.session_vm_allocations a
                     WHERE a.proxmox_vm_id = v.id) AS allocations,
                   EXISTS (SELECT 1
                             FROM forgerange.session_vm_allocations a
                             JOIN forgerange.experience_sessions s ON s.id = a.session_id
                            WHERE a.proxmox_vm_id = v.id
                              AND s.state = ANY(:active)) AS in_use
              FROM forgerange.proxmox_vms v
              LEFT JOIN forgerange.proxmox_nodes n ON n.id = v.node_id
             ORDER BY n.name, v.vm_id, v.created_at
            """
        ),
        {"active": list(ACTIVE_STATES)},
    ).mappings().all()

    bridges = db.execute(
        text(
            """
            SELECT b.id, b.proxmox_node_id AS node_id, n.name AS node_name,
                   b.name, b.state, b.allocated_session_id,
                   s.state AS session_state
              FROM forgerange.network_bridges b
              LEFT JOIN forgerange.proxmox_nodes n ON n.id = b.proxmox_node_id
              LEFT JOIN forgerange.experience_sessions s ON s.id = b.allocated_session_id
             ORDER BY n.name, b.name
            """
        )
    ).mappings().all()

    return {"vms": [dict(v) for v in vms], "bridges": [dict(b) for b in bridges]}


@router.delete("/vms/{vm_record_id}", dependencies=[Depends(_platform_admin)])
def cull_vm_record(vm_record_id: UUID, db: Session = Depends(get_db)):
    row = db.execute(
        text(
            """
            SELECT
              (SELECT count(*) FROM forgerange.session_vm_allocations
                WHERE proxmox_vm_id = :v) AS allocations,
              (SELECT count(*) FROM forgerange.session_vm_allocations a
                 JOIN forgerange.experience_sessions s ON s.id = a.session_id
                WHERE a.proxmox_vm_id = :v AND s.state = ANY(:active)) AS live,
              (SELECT count(*) FROM forgerange.proxmox_target_metadata
                WHERE proxmox_vm_id = :v) AS targets,
              EXISTS (SELECT 1 FROM forgerange.proxmox_vms WHERE id = :v) AS present
            """
        ),
        {"v": vm_record_id, "active": list(ACTIVE_STATES)},
    ).one()

    if not row.present:
        raise HTTPException(status_code=404, detail="VM record not found")
    if row.live:
        raise HTTPException(
            status_code=409,
            detail="This VM belongs to a session that is still active.",
        )
    if row.allocations:
        raise HTTPException(
            status_code=409,
            detail=(
                f"{row.allocations} session allocation(s) refer to this VM; "
                "deleting the record would orphan that history."
            ),
        )
    if row.targets:
        raise HTTPException(
            status_code=409,
            detail="A target is linked to this VM. Unlink it first.",
        )

    db.execute(
        text("DELETE FROM forgerange.proxmox_vms WHERE id = :v"), {"v": vm_record_id}
    )
    db.commit()
    return {"detail": "VM record deleted (the VM on the server was not touched)"}


@router.post("/bridges/{bridge_id}/release", dependencies=[Depends(_platform_admin)])
def release_bridge(bridge_id: UUID, db: Session = Depends(get_db)):
    row = db.execute(
        text(
            """
            SELECT b.id, s.state AS session_state
              FROM forgerange.network_bridges b
              LEFT JOIN forgerange.experience_sessions s ON s.id = b.allocated_session_id
             WHERE b.id = :b
            """
        ),
        {"b": bridge_id},
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Bridge not found")
    if row.session_state in ACTIVE_STATES:
        raise HTTPException(
            status_code=409,
            detail=f"The session using this bridge is {row.session_state}.",
        )

    db.execute(
        text(
            "UPDATE forgerange.network_bridges"
            " SET state = 'available', allocated_session_id = NULL WHERE id = :b"
        ),
        {"b": bridge_id},
    )
    db.commit()
    return {"detail": "Bridge released"}
