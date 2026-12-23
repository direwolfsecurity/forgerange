# app/routes/proxmox_signin.py
#
# One login for a team's Proxmox server (app/services/proxmox_signin.py).
#   /open/{asset_id}     the link students click in ForgeRange
#   /{client_id}/...     what Proxmox and the browser use to sign in
# These answer a browser or Proxmox itself, not the ForgeRange pages, so they
# redirect or show a small page instead of JSON errors.

from __future__ import annotations

import base64
import binascii
from html import escape
from urllib.parse import parse_qs, quote, unquote, urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.proxmox_signin import ProxmoxSignin
from app.services import proxmox_signin as svc
from app.services.lockdown.target import SIGNIN_REALM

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
    if not svc.may_sign_in(db, row, user):
        return _page("This Proxmox server belongs to another team. Teachers sign in with their own Proxmox login.",
                     403)
    code = svc.make_code(db, row, user, nonce=ask["nonce"], challenge=ask["code_challenge"])
    db.commit()
    return RedirectResponse(f"{row.origin}?{urlencode({'code': code, 'state': ask['state']})}", status_code=302,
                            headers={"Cache-Control": "no-store"})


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
