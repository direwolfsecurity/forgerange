# app/routes/proxmox_signin.py
#
# One login for a team's Proxmox server (app/services/proxmox_signin.py).
#   /open/{asset_id}     the link students click in ForgeRange
#   /instructor/{asset_id} "Open as instructor": the password again, then the same way in
#   /{client_id}/...     what Proxmox and the browser use to sign in
# These answer a browser or Proxmox itself, not the ForgeRange pages, so they
# redirect or show a small page instead of JSON errors.

from __future__ import annotations

import base64
import binascii
from html import escape
from typing import Optional
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import get_current_user
from app.db import get_db
from app.models import ProxmoxNode
from app.models.proxmox_signin import ProxmoxSignin
from app.models.range_asset import RangeAsset
from app.services import login_guard
from app.services import proxmox_signin as svc
from app.services.lockdown.target import SIGNIN_REALM, STAFF_GROUP, STAFF_SIGNIN_GROUP
from app.services.operations.admin_log import log_admin
from app.services.team_snapshots import _host as host_of

router = APIRouter(prefix=svc.PATH, tags=["Proxmox"])

BODY_MAX = 10_000


def _page(text: str, status: int) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><title>Proxmox sign-in</title><p>{escape(text)}</p>"
                        '<p><a href="/">Back to ForgeRange</a></p>', status_code=status)


def _who(request: Request, db: Session):
    """The logged-in user, or where to send the browser first."""
    try:
        return get_current_user(request, db), None
    except HTTPException as err:
        if err.status_code == 403:                  # must choose a password first
            return None, RedirectResponse("/", status_code=302)
        here = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return None, RedirectResponse(f"/login?next={quote(here, safe='')}", status_code=302)


def ask_proxmox(row: ProxmoxSignin) -> str:
    """Seam for tests: have the server start a sign-in and give its address."""
    import requests

    from runtime.proxmox_tls import PinnedAdapter
    with requests.Session() as session:
        session.mount("https://", PinnedAdapter(row.fingerprint))
        answer = session.post(f"{row.origin}/api2/json/access/openid/auth-url", timeout=10, verify=False,
                              data={"realm": SIGNIN_REALM, "redirect-url": row.origin})
        answer.raise_for_status()
        return str(answer.json()["data"])


@router.get("/open/{asset_id}")
def open_server(asset_id: UUID, request: Request, db: Session = Depends(get_db)):
    user, first = _who(request, db)
    if first is not None:
        return first
    row = db.get(ProxmoxSignin, asset_id)
    if row is None:
        return _page("One login is not turned on for this server.", 404)
    if svc.may_sign_in(db, row, user):
        try:
            url = ask_proxmox(row)
            if svc.is_our_address(row, url):
                return RedirectResponse(url, status_code=302)
        except Exception:  # noqa: BLE001 - Proxmox's own login page is the way round any problem
            pass
    return RedirectResponse(row.origin, status_code=302)


class InstructorIn(BaseModel):
    password: str = Field(max_length=200, repr=False)
    code: str = Field(default="", max_length=40, repr=False)


def groups_there(address: str, db: Session) -> Optional[set[str]]:
    """Seam for tests: the server's groups, read with the login ForgeRange saved
    for it. None when that isn't possible: then Proxmox itself will tell. Only a team
    server's login may read them all: elsewhere Proxmox would answer with an empty list."""
    from runtime.proxmox_client import ProxmoxClient
    node = next((n for n in db.query(ProxmoxNode).all() if host_of(n.ip_address) == address), None)
    if node is None or node.role != "blue":
        return None
    try:
        return {str(g["groupid"]) for g in ProxmoxClient(str(node.id)).api_get("access/groups") or []}
    except Exception:  # noqa: BLE001
        return None


@router.post("/instructor/{asset_id}")
def open_as_instructor(asset_id: UUID, body: InstructorIn, request: Request, response: Response,
                       db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The Proxmox address that signs this teacher in. Good for two minutes, in this browser only."""
    row = db.get(ProxmoxSignin, asset_id)
    if row is None:
        raise HTTPException(status_code=404, detail="One login is not turned on for this server.")
    if not svc.may_open_as_instructor(db, row, user):
        raise HTTPException(status_code=403, detail="This server's team is not one of yours.")
    login_guard.check(db, request, username=user.username, user=user, password=body.password, code=body.code,
                      wrong=HTTPException(status_code=400, detail="The password is wrong"))
    asset = db.get(RangeAsset, asset_id)

    def log(ok: bool, detail: str) -> None:
        log_admin(db, actor_id=user.id, kind="server.open_as_instructor", server=asset.name, ok=ok, detail=detail)
        db.commit()

    groups = groups_there(urlsplit(row.origin).hostname or "", db)
    if groups is not None and STAFF_SIGNIN_GROUP not in groups:
        log(False, "The server has no instructors group yet")
        raise HTTPException(status_code=409, detail="This server isn't ready for that yet. Run Check permissions, then "
                                                    "Lock down once more (Admin > Proxmox > Team servers).")
    try:
        url = ask_proxmox(row)
    except Exception as e:  # noqa: BLE001
        log(False, f"The server did not start the sign-in ({e.__class__.__name__})")
        raise HTTPException(status_code=502, detail="The server did not answer. Is it switched on?")
    if not svc.is_our_address(row, url):
        log(False, "The server gave an unexpected sign-in address")
        raise HTTPException(status_code=502, detail="The server gave an unexpected sign-in address. "
                                                    "Turn One login off and on again.")
    log(True, "Password checked, sent to Proxmox")
    response.set_cookie(key=svc.PASS_COOKIE, value=svc.make_pass(row, user), max_age=svc.PASS_SECONDS, httponly=True,
                        secure=settings.COOKIE_SECURE, samesite="lax", path=svc.PATH)
    response.headers["Cache-Control"] = "no-store"
    return {"url": url}


def _row(client_id: str, db: Session = Depends(get_db)) -> ProxmoxSignin:
    row = svc.by_client(db, client_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@router.get("/{client_id}/.well-known/openid-configuration")
def discovery(row: ProxmoxSignin = Depends(_row)):
    return svc.discovery(row)


@router.get("/{client_id}/keys")
def keys(row: ProxmoxSignin = Depends(_row)):
    return svc.public_keys(row)


@router.get("/{client_id}/authorize")
def authorize(request: Request, row: ProxmoxSignin = Depends(_row), db: Session = Depends(get_db)):
    ask = request.query_params
    # Only ever send a browser back to the address we have for this server.
    if ask.get("client_id") != row.client_id or (ask.get("redirect_uri") or "").rstrip("/") != row.origin:
        return _page("This sign-in request does not match the server it came from.", 400)
    if (ask.get("response_type") != "code" or ask.get("code_challenge_method") != "S256"
            or not all(ask.get(k) for k in ("state", "nonce", "code_challenge"))):
        return _page("Proxmox sent an incomplete sign-in request.", 400)
    user, first = _who(request, db)
    if first is not None:
        return first
    group = svc.group_for(db, row, user)
    if group is None:
        return _page("This Proxmox server belongs to another team.", 403)
    if group == STAFF_GROUP and not svc.pass_is_good(row, user, request.cookies.get(svc.PASS_COOKIE, "")):
        return _page("Teachers open this server from ForgeRange, with Open as instructor.", 403)
    code = svc.make_code(db, row, user, nonce=ask["nonce"], challenge=ask["code_challenge"])
    db.commit()
    back = RedirectResponse(f"{row.origin}?{urlencode({'code': code, 'state': ask['state']})}", status_code=302,
                            headers={"Cache-Control": "no-store"})
    if group == STAFF_GROUP:
        back.delete_cookie(svc.PASS_COOKIE, path=svc.PATH, secure=settings.COOKIE_SECURE, httponly=True, samesite="lax")
    return back


def _basic(header: str) -> tuple[str, str]:
    try:
        kind, _, value = header.partition(" ")
        name, _, secret = base64.b64decode(value, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return "", ""
    return (unquote(name), unquote(secret)) if kind.lower() == "basic" else ("", "")


@router.post("/{client_id}/token")
async def token(request: Request, row: ProxmoxSignin = Depends(_row), db: Session = Depends(get_db)):
    headers = {"Cache-Control": "no-store"}
    body = await request.body()
    if len(body) > BODY_MAX:
        return JSONResponse({"error": "invalid_request"}, status_code=400, headers=headers)
    form = {k: v[0] for k, v in parse_qs(body.decode("utf-8", "replace")).items()}
    name, secret = _basic(request.headers.get("authorization", ""))
    if name != row.client_id or not svc.secret_matches(row, secret):
        return JSONResponse({"error": "invalid_client"}, status_code=401, headers=headers)
    if form.get("grant_type") != "authorization_code" or (form.get("redirect_uri") or "").rstrip("/") != row.origin:
        return JSONResponse({"error": "invalid_request"}, status_code=400, headers=headers)

    def swap():
        answer = svc.use_code(db, row, code=form.get("code", ""), verifier=form.get("code_verifier", ""))
        db.commit()
        return answer
    answer = await run_in_threadpool(swap)
    if answer is None:
        return JSONResponse({"error": "invalid_grant"}, status_code=400, headers=headers)
    return JSONResponse(answer, headers=headers)


@router.get("/{client_id}/userinfo")
def userinfo(request: Request, row: ProxmoxSignin = Depends(_row)):
    """The backup server asks this right after the token. Proxmox itself is told not to."""
    kind, _, note = request.headers.get("authorization", "").partition(" ")
    person = svc.who_is(row, note) if kind.lower() == "bearer" else None
    if person is None:
        return JSONResponse({"error": "invalid_token"}, status_code=401, headers={"WWW-Authenticate": "Bearer"})
    return JSONResponse(person, headers={"Cache-Control": "no-store"})
