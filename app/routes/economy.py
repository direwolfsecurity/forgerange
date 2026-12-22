# app/routes/economy.py
#
# Play > Economy: the resources of this organization's ClassCoin economy, each
# with a button that opens it signed in.
# Range > Economy: connect the economy (forgerange.json), see each resource,
# send the player list now, and get the one line that adds a Pi.
#
# The browser never sees a resource server's token.

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.orgs import single_org_id
from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import get_db
from app.models import Organization
from app.models.economy import EconomyResource
from app.services import economy
from app.services.operations.admin_log import log_admin
from app.services.team_equipment import is_platform_admin

router = APIRouter(prefix="/api/economy", tags=["Economy"])


class ResourceOut(BaseModel):
    id: UUID
    name: str
    label: str
    unit: Optional[str] = None


class PlayOut(BaseModel):
    resources: list[ResourceOut]
    wallet_linked: bool


class OpenOut(BaseModel):
    url: str


class AdminResourceOut(ResourceOut):
    public_url: str
    status: dict
    last_sync: Optional[dict]
    last_sync_at: Optional[str]


class AdminOut(BaseModel):
    resources: list[AdminResourceOut]
    players: int
    wallets_linked: int


class ConnectionIn(BaseModel):
    connection: dict
    org_id: Optional[UUID] = None


class RigIn(BaseModel):
    rig_id: str = Field(min_length=1, max_length=20)
    rig_class: Literal["dedicated", "city"] = "dedicated"
    city_system: str = Field(default="", max_length=60)


class RigOut(BaseModel):
    command: str


def _operator(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


def _operator_org(db: Session, user, requested: Optional[UUID]) -> UUID:
    """Operators work on their own organization; a platform admin may choose."""
    own = getattr(user, "org_id", None)
    org_id = (requested or single_org_id() or own) if is_platform_admin(user) else own
    if org_id is None:
        raise HTTPException(status_code=422, detail="Choose the organization (org_id)")
    if requested and requested != org_id:
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    if db.get(Organization, org_id) is None:
        raise HTTPException(status_code=422, detail="Unknown organization")
    return org_id


def _resource(db: Session, resource_id: UUID, org_id: Optional[UUID]) -> EconomyResource:
    """org_id None = any organization (platform admin). Another one's is a 404."""
    row = db.get(EconomyResource, resource_id)
    if row is None or (org_id is not None and row.org_id != org_id):
        raise HTTPException(status_code=404, detail="No such resource")
    return row


def _operator_resource(db: Session, user, resource_id: UUID) -> EconomyResource:
    if is_platform_admin(user):
        return _resource(db, resource_id, None)
    return _resource(db, resource_id, _operator_org(db, user, None))


def _fail(resource: EconomyResource, err: economy.EconomyError):
    raise HTTPException(status_code=err.status, detail=f"{economy.label(resource)}: {err}")


def _resource_out(row: EconomyResource) -> dict:
    return {"id": row.id, "name": row.name, "label": economy.label(row), "unit": (row.info or {}).get("unit")}


def _admin_out(db: Session, org_id: UUID) -> dict:
    rows = economy.resources_of(db, org_id)
    players, _ = economy.players_of(db, org_id)
    live = economy.live_status(rows)
    return {
        "resources": [
            {**_resource_out(r), "public_url": r.public_url, "status": live[r.id], "last_sync": r.last_sync,
             "last_sync_at": r.last_sync_at.isoformat() if r.last_sync_at else None}
            for r in rows
        ],
        "players": len(players),
        "wallets_linked": sum(1 for p in players.values() if p.wallet_address),
    }


# ------------------------------------------------------------
# Everyone
# ------------------------------------------------------------

@router.get("", response_model=PlayOut)
def my_resources(db: Session = Depends(get_db), user=Depends(get_current_user)):
    org_id = getattr(user, "org_id", None) or (single_org_id() if is_platform_admin(user) else None)
    rows = economy.resources_of(db, org_id) if org_id else []
    if rows:
        economy.sync_if_stale(db, org_id)
    return {"resources": [_resource_out(r) for r in rows],
            "wallet_linked": bool(getattr(user, "wallet_address", None))}


@router.post("/resources/{resource_id}/open", response_model=OpenOut)
def open_resource(resource_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The address to open. For a player it signs them in, once, for a minute."""
    if is_platform_admin(user):
        row = _resource(db, resource_id, None)
    else:
        org_id = getattr(user, "org_id", None)
        if org_id is None:
            raise HTTPException(status_code=404, detail="No such resource")
        row = _resource(db, resource_id, org_id)
    try:
        url = economy.open_url(db, row, user)
    except economy.EconomyError as err:
        _fail(row, err)
    economy.sync_if_stale(db, row.org_id)
    return {"url": url}


# ------------------------------------------------------------
# Range operators
# ------------------------------------------------------------

@router.get("/admin", response_model=AdminOut)
def admin_overview(org_id: Optional[UUID] = None, db: Session = Depends(get_db), user=Depends(_operator)):
    return _admin_out(db, _operator_org(db, user, org_id))


@router.put("/connection", response_model=AdminOut)
def connect(body: ConnectionIn, db: Session = Depends(get_db), user=Depends(_operator)):
    """Load forgerange.json (it replaces the old one) and send the players."""
    org_id = _operator_org(db, user, body.org_id)
    try:
        items = economy.read_connection(body.connection)
    except economy.EconomyError as err:
        raise HTTPException(status_code=err.status, detail=str(err)) from None
    economy.save_connection(db, org_id, items)
    log_admin(db, actor_id=getattr(user, "id", None), kind="economy.connect", server="economy",
              detail="Connected " + ", ".join(i["name"] for i in items))
    economy.sync_players(db, org_id, getattr(user, "username", None) or "forgerange")
    db.commit()
    return _admin_out(db, org_id)


@router.delete("/connection", status_code=204)
def disconnect(org_id: Optional[UUID] = None, db: Session = Depends(get_db), user=Depends(_operator)):
    """Forget the resources here. The servers, chains and players stay as they are."""
    for row in economy.resources_of(db, _operator_org(db, user, org_id)):
        db.delete(row)
    log_admin(db, actor_id=getattr(user, "id", None), kind="economy.disconnect", server="economy",
              detail="Disconnected the economy")
    db.commit()


@router.post("/sync", response_model=AdminOut)
def sync_now(org_id: Optional[UUID] = None, db: Session = Depends(get_db), user=Depends(_operator)):
    org = _operator_org(db, user, org_id)
    economy.sync_players(db, org, getattr(user, "username", None) or "forgerange")
    db.commit()
    return _admin_out(db, org)


@router.post("/resources/{resource_id}/rigs", response_model=RigOut)
def add_rig(resource_id: UUID, body: RigIn, db: Session = Depends(get_db), user=Depends(_operator)):
    """One line to run on a Pi. It works once, for 24 hours."""
    row = _operator_resource(db, user, resource_id)
    try:
        command = economy.rig_join(row, body.rig_id.strip().lower(), body.rig_class, body.city_system.strip())
    except economy.EconomyError as err:
        _fail(row, err)
    log_admin(db, actor_id=getattr(user, "id", None), kind="economy.rig", server=row.name, target=body.rig_id,
              detail=f"Made a join line for rig {body.rig_id}")
    db.commit()
    return {"command": command}
