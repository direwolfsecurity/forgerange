# app/routes/infrastructure.py
#
# Inventory of what the runtime has recorded against the Proxmox nodes:
# provisioned VMs (proxmox_vms) and the network bridge pool. Platform admin
# only; no org owns any of it.
#
# These are DATABASE records. Culling a VM or releasing a bridge here never
# calls Proxmox: it cannot destroy a VM on the server.

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.policies import assert_platform_admin
from app.core.security import get_current_user
from app.db import get_db
from app.services.guest_marks import PURPOSES, eligible_for_sessions
from runtime.heartbeat import SERVICES, service_state

router = APIRouter(prefix="/api/infrastructure", tags=["Infrastructure"])


def make_proxmox_client(node_id: str):
    """Seam for tests; the real client logs in to Proxmox on construction."""
    from runtime.proxmox_client import ProxmoxClient

    return ProxmoxClient(node_id)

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


class GuestMarkOut(BaseModel):
    purpose: str  # platform | development | city
    group_name: str | None
    note: str | None
    # The guest now has a different name than when it was marked. Protection
    # follows the id, so it still applies; this flags a possibly reused id.
    name_changed: bool


class GuestMarkIn(BaseModel):
    purpose: str = Field(pattern="^(" + "|".join(PURPOSES) + ")$")
    group_name: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class LiveGuestOut(BaseModel):
    vmid: int
    type: str  # qemu | lxc
    name: str | None
    pve_node: str | None
    status: str | None
    cpus: float | None
    mem_used: int | None
    mem_max: int | None
    uptime_s: int | None
    tags: list[str]
    # ForgeRange holds a provisioning record with this VM id AND name on this
    # node. (The id alone is not enough: Proxmox reuses ids, and old records
    # outlive the VMs they described.)
    recorded: bool
    mark: GuestMarkOut | None
    # May be offered as a target / experience VM (unmarked guests only).
    eligible: bool


class LiveInventoryOut(BaseModel):
    guests: list[LiveGuestOut]
    templates: list[LiveGuestOut]


class ServiceOut(BaseModel):
    service: str
    label: str
    state: str  # alive | stale | never
    last_beat: str | None
    age_s: float | None
    started_at: str | None
    host: str | None
    pid: int | None
    detail: dict


class QueueOut(BaseModel):
    queued: int
    oldest_queued_age_s: float | None


class ServicesOut(BaseModel):
    services: list[ServiceOut]
    queue: QueueOut


class StaleRecordsOut(BaseModel):
    record_ids: list[UUID]
    guests_checked: int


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


def _read_guests(db: Session, node_id: UUID) -> list[dict]:
    """Raw VM/container resources Proxmox reports for a node.

    404 if the node is unknown; 502 if Proxmox cannot be read. Callers that
    act on absence (stale records) rely on the 502: a server that did not
    answer must never look like a server with no guests.
    """
    exists = db.execute(
        text("SELECT 1 FROM forgerange.proxmox_nodes WHERE id = :n"), {"n": node_id}
    ).scalar()
    if not exists:
        raise HTTPException(status_code=404, detail="Proxmox node not found")

    try:
        return make_proxmox_client(str(node_id)).list_guests()
    except Exception as exc:  # unreachable, bad credentials, TLS, timeout
        raise HTTPException(
            status_code=502, detail=f"Could not read from Proxmox: {exc}"
        )


@router.get(
    "/nodes/{node_id}/live",
    response_model=LiveInventoryOut,
    dependencies=[Depends(_platform_admin)],
)
def live_inventory(node_id: UUID, db: Session = Depends(get_db)):
    """What Proxmox itself reports for this node: guests and templates."""
    resources = _read_guests(db, node_id)

    recorded = {
        (r[0], r[1])
        for r in db.execute(
            text(
                "SELECT vm_id, name FROM forgerange.proxmox_vms"
                " WHERE node_id = :n AND vm_id IS NOT NULL"
            ),
            {"n": node_id},
        )
    }

    marks = {
        m.vmid: m
        for m in db.execute(
            text(
                "SELECT vmid, purpose, group_name, note, name_when_marked"
                " FROM forgerange.proxmox_guest_marks WHERE node_id = :n"
            ),
            {"n": node_id},
        )
    }

    guests, templates = [], []
    for r in resources:
        if r.get("type") not in ("qemu", "lxc") or r.get("vmid") is None:
            continue
        item = {
            "vmid": int(r["vmid"]),
            "type": r["type"],
            "name": r.get("name"),
            "pve_node": r.get("node"),
            "status": r.get("status"),
            "cpus": r.get("maxcpu"),
            "mem_used": r.get("mem"),
            "mem_max": r.get("maxmem"),
            "uptime_s": r.get("uptime"),
            "tags": [t for t in (r.get("tags") or "").replace(",", ";").split(";") if t],
            "recorded": (int(r["vmid"]), r.get("name")) in recorded,
        }
        m = marks.get(item["vmid"])
        item["mark"] = (
            {
                "purpose": m.purpose,
                "group_name": m.group_name,
                "note": m.note,
                "name_changed": m.name_when_marked != r.get("name"),
            }
            if m
            else None
        )
        item["eligible"] = eligible_for_sessions(m.purpose if m else None)
        (templates if r.get("template") else guests).append(item)

    key = lambda i: i["vmid"]
    return {"guests": sorted(guests, key=key), "templates": sorted(templates, key=key)}


@router.get(
    "/nodes/{node_id}/stale-records",
    response_model=StaleRecordsOut,
    dependencies=[Depends(_platform_admin)],
)
def stale_records(node_id: UUID, db: Session = Depends(get_db)):
    """Provisioning records on this node that match nothing Proxmox has now.

    A record is live only if a guest has the same VM id AND name (ids are
    reused). Report only: deleting still goes through DELETE /vms/{id}, which
    refuses records tied to active sessions or history.
    """
    resources = _read_guests(db, node_id)
    live = {
        (int(r["vmid"]), r.get("name"))
        for r in resources
        if r.get("type") in ("qemu", "lxc") and r.get("vmid") is not None
    }

    rows = db.execute(
        text(
            "SELECT id, COALESCE(vm_id, ct_id) AS ident, name"
            " FROM forgerange.proxmox_vms WHERE node_id = :n"
        ),
        {"n": node_id},
    ).all()

    stale = [r.id for r in rows if r.ident is None or (r.ident, r.name) not in live]
    return {"record_ids": stale, "guests_checked": len(live)}


@router.put(
    "/nodes/{node_id}/guests/{vmid}/mark",
    response_model=GuestMarkOut,
    dependencies=[Depends(_platform_admin)],
)
def mark_guest(node_id: UUID, vmid: int, body: GuestMarkIn, db: Session = Depends(get_db)):
    """Mark a live guest as platform or development (or change its mark)."""
    guest = next(
        (r for r in _read_guests(db, node_id)
         if r.get("type") in ("qemu", "lxc") and r.get("vmid") == vmid),
        None,
    )
    if guest is None:
        raise HTTPException(
            status_code=404, detail=f"No guest with id {vmid} on this node"
        )

    db.execute(
        text(
            """
            INSERT INTO forgerange.proxmox_guest_marks
                (node_id, vmid, purpose, group_name, note, name_when_marked)
            VALUES (:n, :v, :p, :g, :note, :name)
            ON CONFLICT (node_id, vmid) DO UPDATE
               SET purpose = EXCLUDED.purpose,
                   group_name = EXCLUDED.group_name,
                   note = EXCLUDED.note,
                   name_when_marked = EXCLUDED.name_when_marked,
                   updated_at = now()
            """
        ),
        {
            "n": node_id, "v": vmid, "p": body.purpose, "g": body.group_name,
            "note": body.note, "name": guest.get("name"),
        },
    )
    db.commit()
    return {
        "purpose": body.purpose, "group_name": body.group_name,
        "note": body.note, "name_changed": False,
    }


@router.delete(
    "/nodes/{node_id}/guests/{vmid}/mark",
    dependencies=[Depends(_platform_admin)],
)
def unmark_guest(node_id: UUID, vmid: int, db: Session = Depends(get_db)):
    """Remove a guest's mark. Does not touch the guest."""
    db.execute(
        text(
            "DELETE FROM forgerange.proxmox_guest_marks"
            " WHERE node_id = :n AND vmid = :v"
        ),
        {"n": node_id, "v": vmid},
    )
    db.commit()
    return {"detail": "Mark removed"}


@router.get(
    "/services",
    response_model=ServicesOut,
    dependencies=[Depends(_platform_admin)],
)
def services_status(db: Session = Depends(get_db)):
    """Are the background services running, and is anything waiting for them?

    Nothing here starts or stops a service; it only reports their heartbeats
    (runtime/heartbeat.py). A queued session with no live session worker will
    sit there indefinitely, which is the thing worth noticing.
    """
    now = datetime.now(timezone.utc)
    rows = {
        r.service: r
        for r in db.execute(
            text(
                "SELECT service, started_at, last_beat, interval_s, host, pid, detail"
                " FROM forgerange.service_heartbeats"
            )
        )
    }

    out = []
    for name, label in SERVICES.items():
        r = rows.get(name)
        out.append(
            {
                "service": name,
                "label": label,
                "state": service_state(r.last_beat if r else None,
                                       r.interval_s if r else 15, now),
                "last_beat": r.last_beat.isoformat() if r else None,
                "age_s": (now - r.last_beat).total_seconds() if r else None,
                "started_at": r.started_at.isoformat() if r else None,
                "host": r.host if r else None,
                "pid": r.pid if r else None,
                "detail": (r.detail or {}) if r else {},
            }
        )

    q = db.execute(
        text(
            "SELECT count(*) AS n,"
            " EXTRACT(EPOCH FROM (now() - min(created_at))) AS oldest"
            " FROM forgerange.experience_sessions WHERE state = 'queued'"
        )
    ).one()
    return {
        "services": out,
        "queue": {"queued": q.n, "oldest_queued_age_s": float(q.oldest) if q.oldest is not None else None},
    }
