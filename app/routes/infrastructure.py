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
from app.services.bridges import bridges_in_config, is_bridge, is_management, registrable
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


class StorageOut(BaseModel):
    name: str
    type: str | None
    content: list[str]
    active: bool
    shared: bool
    used: int | None
    total: int | None


class HostOut(BaseModel):
    name: str
    uptime_s: int | None
    cpus: int | None
    cpu_pct: float | None
    mem_used: int | None
    mem_available: int | None
    mem_total: int | None
    load: list[float]
    pve_version: str | None
    kernel: str | None
    storage: list[StorageOut]
    # The hand-set number of sessions this node may run at once. Shown beside
    # the real figures; nothing derives one from the other.
    configured_capacity: int


class AttachedGuest(BaseModel):
    vmid: int
    name: str | None
    type: str
    template: bool  # a template never runs; it only references the bridge
    purpose: str | None  # platform | development | city when marked


class LiveBridgeOut(BaseModel):
    name: str
    active: bool
    ports: str | None
    management: bool
    attached: list[AttachedGuest]
    in_pool: bool
    pool_id: UUID | None
    pool_state: str | None  # available | allocated
    registrable: bool
    reason: str | None
    # In the pool as available, yet guests are attached: probably left over from
    # a session that ended without cleaning up. A new session would land on top.
    warning: str | None


class MissingBridgeOut(BaseModel):
    id: UUID
    name: str
    state: str


class BridgesOut(BaseModel):
    bridges: list[LiveBridgeOut]
    missing_on_server: list[MissingBridgeOut]
    attachments_verified: bool


class BridgeIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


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


# ---------------------------------------------------------------------------
# Host view and bridge pool. Everything here only READS the Proxmox server; the
# one write is a row in network_bridges (the session pool). Nothing creates,
# changes or deletes a bridge on the host: a bad change to host networking can
# cut off management access.
# ---------------------------------------------------------------------------

def _open(db: Session, node_id: UUID):
    """The node's configured capacity, a Proxmox client and its hostname."""
    row = db.execute(
        text("SELECT max_concurrent_sessions FROM forgerange.proxmox_nodes WHERE id = :n"),
        {"n": node_id},
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Proxmox node not found")
    try:
        client = make_proxmox_client(str(node_id))
        return client, client.discover_node_hostname(), row.max_concurrent_sessions
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not read from Proxmox: {exc}")


@router.get(
    "/nodes/{node_id}/host",
    response_model=HostOut,
    dependencies=[Depends(_platform_admin)],
)
def host_view(node_id: UUID, db: Session = Depends(get_db)):
    """The node's real CPU, memory, load and storage."""
    client, host, capacity = _open(db, node_id)
    try:
        st = client.node_status(node_hostname=host)
        storage = client.list_node_storage(node_hostname=host)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not read from Proxmox: {exc}")

    mem = st.get("memory") or {}
    cpu = st.get("cpu")
    return {
        "name": host,
        "uptime_s": st.get("uptime"),
        "cpus": (st.get("cpuinfo") or {}).get("cpus"),
        "cpu_pct": round(cpu * 100, 1) if cpu is not None else None,
        "mem_used": mem.get("used"),
        "mem_available": mem.get("available"),
        "mem_total": mem.get("total"),
        "load": [float(x) for x in (st.get("loadavg") or [])],
        "pve_version": st.get("pveversion"),
        "kernel": st.get("kversion"),
        "storage": [
            {
                "name": d.get("storage"),
                "type": d.get("type"),
                "content": [c for c in (d.get("content") or "").split(",") if c],
                "active": bool(d.get("active")),
                "shared": bool(d.get("shared")),
                "used": d.get("used"),
                "total": d.get("total"),
            }
            for d in storage
        ],
        "configured_capacity": capacity,
    }


def _bridge_view(db: Session, node_id: UUID, client, host: str):
    """Live bridges with what is attached to each, joined to the session pool."""
    try:
        networks = client.list_node_networks(node_hostname=host)
        guests = [
            g for g in client.list_guests()
            if g.get("type") in ("qemu", "lxc") and g.get("vmid") is not None
        ]
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not read from Proxmox: {exc}")

    marks = {
        m.vmid: m.purpose
        for m in db.execute(
            text("SELECT vmid, purpose FROM forgerange.proxmox_guest_marks WHERE node_id = :n"),
            {"n": node_id},
        )
    }

    attached: dict[str, list[dict]] = {}
    verified = True
    for g in guests:
        try:
            cfg = client.guest_config(
                int(g["vmid"]), g["type"], node_hostname=g.get("node") or host
            )
        except Exception:
            verified = False  # fail closed: we cannot say what is attached
            continue
        for br in bridges_in_config(cfg):
            attached.setdefault(br, []).append(
                {
                    "vmid": int(g["vmid"]),
                    "name": g.get("name"),
                    "type": g["type"],
                    "template": bool(g.get("template")),
                    "purpose": marks.get(int(g["vmid"])),
                }
            )

    pool = {
        r.name: r
        for r in db.execute(
            text("SELECT id, name, state FROM forgerange.network_bridges WHERE proxmox_node_id = :n"),
            {"n": node_id},
        )
    }

    live_names, rows = set(), []
    for iface in sorted((i for i in networks if is_bridge(i)), key=lambda i: i["iface"]):
        name = iface["iface"]
        live_names.add(name)
        att = attached.get(name, [])
        member = pool.get(name)
        ok, reason = registrable(
            management=is_management(iface),
            in_pool=member is not None,
            marked=[a["name"] or str(a["vmid"]) for a in att if a["purpose"]],
            verified=verified,
        )
        rows.append(
            {
                "name": name,
                "active": bool(iface.get("active")),
                "ports": iface.get("bridge_ports") or None,
                "management": is_management(iface),
                "attached": att,
                "in_pool": member is not None,
                "pool_id": member.id if member else None,
                "pool_state": member.state if member else None,
                "registrable": ok,
                "reason": reason,
                "warning": (
                    "Marked available in the pool, but guests are attached: "
                    + ", ".join(a["name"] or str(a["vmid"]) for a in att if not a["template"])
                    + ". Likely left over from an ended session."
                    if member is not None
                    and member.state == "available"
                    and any(not a["template"] for a in att)
                    else None
                ),
            }
        )

    missing = [
        {"id": r.id, "name": r.name, "state": r.state}
        for r in pool.values()
        if r.name not in live_names
    ]
    return rows, missing, verified


@router.get(
    "/nodes/{node_id}/bridges",
    response_model=BridgesOut,
    dependencies=[Depends(_platform_admin)],
)
def node_bridges(node_id: UUID, db: Session = Depends(get_db)):
    """Bridges on the server, which are in the session pool, and which may be added."""
    client, host, _ = _open(db, node_id)
    rows, missing, verified = _bridge_view(db, node_id, client, host)
    return {"bridges": rows, "missing_on_server": missing, "attachments_verified": verified}


@router.post(
    "/nodes/{node_id}/bridges",
    status_code=201,
    dependencies=[Depends(_platform_admin)],
)
def register_bridge(node_id: UUID, body: BridgeIn, db: Session = Depends(get_db)):
    """Add an existing server bridge to the session pool. Re-checked here: the
    page's view is never trusted. Does not touch the server."""
    client, host, _ = _open(db, node_id)
    rows, _missing, verified = _bridge_view(db, node_id, client, host)
    entry = next((r for r in rows if r["name"] == body.name), None)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"No bridge named {body.name!r} on this node")
    if not entry["registrable"]:
        raise HTTPException(
            status_code=409 if verified else 502,
            detail=f"{body.name}: {entry['reason']}",
        )

    db.execute(
        text(
            "INSERT INTO forgerange.network_bridges (proxmox_node_id, name, state)"
            " VALUES (:n, :name, 'available')"
        ),
        {"n": node_id, "name": body.name},
    )
    db.commit()
    return {"detail": f"{body.name} added to the session pool"}


@router.delete("/bridges/{bridge_id}", dependencies=[Depends(_platform_admin)])
def remove_bridge(bridge_id: UUID, db: Session = Depends(get_db)):
    """Remove a bridge from the session pool (a record only; the bridge stays
    on the server). Refused while a session holds it."""
    row = db.execute(
        text("SELECT state FROM forgerange.network_bridges WHERE id = :b"), {"b": bridge_id}
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Bridge not found")
    if row.state != "available":
        raise HTTPException(
            status_code=409, detail="A session holds this bridge. Release it first."
        )
    db.execute(text("DELETE FROM forgerange.network_bridges WHERE id = :b"), {"b": bridge_id})
    db.commit()
    return {"detail": "Bridge removed from the pool (the bridge on the server was not touched)"}
