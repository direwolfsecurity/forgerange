# app/routes/greyctl.py
#
# Admin > Range > Grey control: the greyctl dashboard, so the teacher can see
# and change the fake internet without SSH to the control server.
#
# Read: health, the grey servers, snapshots, exercises, MQTT, the mirror.
# Change (token scope "exercise"): save or restore a snapshot (never "zero"),
# MQTT mode, forget MQTT's retained messages, the mirror's offline mode, and
# send everything to the grey servers again. Reset to zero is not here: it
# stays on the control server (sudo greyctl reset).

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import get_db
from app.services import greyctl
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/range/greyctl", tags=["Range control (greyctl)"])


def _platform_admin(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


def _fail(err: greyctl.GreyError):
    raise HTTPException(status_code=err.status, detail=str(err))


class SnapshotIn(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    note: str = Field(default="", max_length=200)


class MqttIn(BaseModel):
    mode: Optional[Literal["open", "secure"]] = None
    anonymous_read: Optional[Literal["yes", "no"]] = None


class MirrorIn(BaseModel):
    offline: Literal["yes", "no"]


def _change(db: Session, user, kind: str, method: str, path: str, body: Optional[dict], detail: str) -> dict:
    try:
        answer = greyctl.call(method, path, body, timeout=greyctl.CHANGE_TIMEOUT)
    except greyctl.GreyError as err:
        log_admin(db, actor_id=getattr(user, "id", None), kind=kind, server="greyctl", ok=False, detail=str(err))
        db.commit()
        _fail(err)
    log_admin(db, actor_id=getattr(user, "id", None), kind=kind, server="greyctl", detail=detail)
    db.commit()
    return {"report": answer.get("report") or [], "overview": greyctl.overview()}


@router.get("")
def overview(_user=Depends(_platform_admin)):
    return greyctl.overview()


@router.post("/snapshots")
def save_snapshot(body: SnapshotIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    if not greyctl.NAME_RE.match(body.name) or body.name == "zero":
        raise HTTPException(status_code=422, detail="Lower-case letters, digits and -, up to 32 characters. "
                                                    "zero is saved on the control server only.")
    return _change(db, user, "greyctl.snapshot", "POST", "/v1/snapshots",
                   {"name": body.name, "note": body.note, "replace": True}, f"Saved snapshot {body.name}")


@router.post("/snapshots/{name}/restore")
def restore_snapshot(name: str, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    if not greyctl.NAME_RE.match(name) or name == "zero":
        raise HTTPException(status_code=422, detail="Restore zero on the control server: sudo greyctl reset")
    return _change(db, user, "greyctl.restore", "POST", f"/v1/snapshots/{name}/restore", None,
                   f"Restored snapshot {name}")


@router.post("/mqtt")
def set_mqtt(body: MqttIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    payload = body.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(status_code=422, detail="Give mode or anonymous_read")
    return _change(db, user, "greyctl.mqtt", "POST", "/v1/mqtt", payload,
                   "MQTT " + ", ".join(f"{k} {v}" for k, v in payload.items()))


@router.post("/mqtt/clear")
def clear_mqtt(db: Session = Depends(get_db), user=Depends(_platform_admin)):
    return _change(db, user, "greyctl.mqtt", "POST", "/v1/mqtt/clear", None, "MQTT retained messages cleared")


@router.post("/mirror")
def set_mirror(body: MirrorIn, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    return _change(db, user, "greyctl.mirror", "POST", "/v1/mirror", {"offline": body.offline},
                   f"Mirror offline {body.offline}")


@router.post("/apply")
def apply_all(db: Session = Depends(get_db), user=Depends(_platform_admin)):
    return _change(db, user, "greyctl.apply", "POST", "/v1/apply", None, "Sent everything to the grey servers again")
