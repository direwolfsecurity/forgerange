# app/routes/phone_code.py
#
# My account: turn a phone code (2FA) on or off for your own login. Optional,
# and only for teacher and admin accounts. Lost phone: a recovery code, or
# scripts/turn_off_phone_code.py on the server.

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models import User
from app.services import login_guard, phone_codes
from app.services.operations.admin_log import log_admin

router = APIRouter(prefix="/api/me/phone-code", tags=["Me"])


class StartIn(BaseModel):
    password: str = Field(max_length=200, repr=False)


class ConfirmIn(BaseModel):
    code: str = Field(max_length=40, repr=False)


class OffIn(StartIn):
    code: str = Field(default="", max_length=40, repr=False)


def _staff(user: User = Depends(get_current_user)) -> User:
    if not phone_codes.allowed(user):
        raise HTTPException(status_code=403, detail="Phone codes are for teacher and admin accounts.")
    return user


def _check(db: Session, request: Request, user: User, password: str, code: str = "") -> None:
    login_guard.check(db, request, username=user.username, user=user, password=password, code=code,
                      wrong=HTTPException(status_code=400, detail="The password is wrong"))


@router.get("")
def phone_code_state(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"allowed": phone_codes.allowed(user), "on": phone_codes.is_on(db, user),
            "recovery_left": phone_codes.recovery_left(db, user)}


@router.post("/start")
def start(body: StartIn, request: Request, response: Response, db: Session = Depends(get_db),
          user: User = Depends(_staff)):
    """The QR code for the phone. Nothing changes at login until /confirm."""
    if phone_codes.is_on(db, user):
        raise HTTPException(status_code=409, detail="Your phone code is already on. Turn it off first.")
    _check(db, request, user, body.password)
    secret = phone_codes.begin(db, user)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"secret": secret, "picture": phone_codes.qr_picture(phone_codes.app_link(user.username, secret))}


@router.post("/confirm")
def confirm(body: ConfirmIn, response: Response, db: Session = Depends(get_db), user: User = Depends(_staff)):
    codes = phone_codes.confirm(db, user, body.code)
    if codes is None:
        raise HTTPException(status_code=400, detail="That code is not right. Check that the clock on your phone and "
                                                    "on the ForgeRange server are correct, then type the next code.")
    log_admin(db, actor_id=user.id, kind="login.phone_code", target=user.username, detail="Turned on")
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"recovery_codes": codes}


@router.post("/off", status_code=204)
def off(body: OffIn, request: Request, db: Session = Depends(get_db), user: User = Depends(_staff)):
    _check(db, request, user, body.password, body.code)
    if phone_codes.turn_off(db, user):
        log_admin(db, actor_id=user.id, kind="login.phone_code", target=user.username, detail="Turned off")
    db.commit()
