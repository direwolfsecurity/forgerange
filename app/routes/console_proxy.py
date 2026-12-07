# app/routes/console_proxy.py
"""
Console WebSocket relay.

Proxmox's own vncwebsocket endpoint requires a PVEAuthCookie for the Proxmox
realm on the connecting request — a vncproxy ticket alone doesn't clear that
bar, and a student's browser (authenticated only to this app) never has a
Proxmox cookie and can't be handed one cross-origin. This route is what
closes that gap: it authenticates the student the normal way (our own
session cookie), then server-side opens the real Proxmox console socket
using this app's own stored Proxmox login (never exposed to the browser),
and relays bytes both directions. The browser only ever talks to us.

Noted honestly (per the play_and_evidence design doc's spirit): PVE vnc
tickets are short-lived and single-use by design — a fresh one is minted per
connection, never cached or reused. Reconnect-on-drop / backoff policy is
HUD-slice work; this relay is a straight pipe with no retry logic.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote
from uuid import UUID

import websockets
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.security import ALGORITHM, SECRET_KEY
from app.db import get_db
from app.models import Experience, User
from app.routes.sessions import _can_view_session

from runtime.proxmox_client import ProxmoxClient
from runtime.proxmox_tls import pinned_ssl_context
from runtime.uow import RuntimeUnitOfWork

LOG = logging.getLogger(__name__)

router = APIRouter(tags=["Sessions"])

def _get_current_user_ws(websocket: WebSocket, db: Session) -> User | None:
    token = websocket.cookies.get("session")
    if not token:
        auth_header = websocket.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
    if not token:
        return None

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            return None
        user_uuid = UUID(user_id)
    except (JWTError, ValueError, TypeError):
        return None

    return db.query(User).filter(User.id == user_uuid).first()


@router.websocket("/api/sessions/{session_id}/console/socket")
async def console_socket(
    websocket: WebSocket,
    session_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    current_user = _get_current_user_ws(websocket, db)
    if current_user is None:
        await websocket.close(code=4401)
        return

    with RuntimeUnitOfWork() as uow:
        session = uow.sessions.get_session_by_id(session_id)
        if session is None:
            await websocket.close(code=4404)
            return

        experience = (
            db.query(Experience).filter(Experience.id == session.experience_id).first()
        )
        if experience is None:
            await websocket.close(code=4404)
            return

        if not _can_view_session(
            db,
            current_user,
            owning_participant_id=session.participant_id,
            experience=experience,
        ):
            await websocket.close(code=4403)
            return

        if session.state != "running":
            await websocket.close(code=4409)
            return

        allocations = uow.session_vm_allocations.list_for_session(session_id)
        participant_allocation = next(
            (a for a in allocations if a.role == "participant"), None
        )
        if participant_allocation is None:
            await websocket.close(code=4404)
            return

        proxmox_vm = uow.proxmox_vms.get_by_id(participant_allocation.proxmox_vm_id)
        if proxmox_vm is None or proxmox_vm.vm_id is None:
            await websocket.close(code=4404)
            return

        vmid = proxmox_vm.vm_id
        node_id = session.proxmox_node_id

    await relay_console(websocket, node_id=node_id, vmid=vmid, label=f"session {session_id}")


# --- One-time console tickets -----------------------------------------------
#
# Proxmox's console asks for a VNC password once the socket is open. The
# browser's noVNC must answer it, so it needs that password BEFORE it opens
# the socket. mint_console() asks Proxmox for a console (a ticket plus a
# one-time random password), keeps the ticket here for a minute, and hands
# back an id and the password. The socket then takes the id (once only) and
# opens the console that was minted. One backend process (uvicorn without
# --workers), so a plain dict is enough.

CONSOLE_TICKET_SECONDS = 60


@dataclass
class PendingConsole:
    owner: str
    node_id: str
    node_hostname: str
    vmid: int
    port: str
    ticket: str
    expires: float


_pending: dict[str, PendingConsole] = {}
_pending_lock = threading.Lock()


def mint_console(*, node_id, vmid: int, owner: str) -> tuple[str, str]:
    """Ask Proxmox for a console of this VM. Returns (ticket_id, vnc_password).
    `owner` is whatever the socket must match later (e.g. "practice:<run>:<user>")."""
    proxmox = ProxmoxClient(str(node_id))
    node_hostname = proxmox.discover_node_hostname()
    data = proxmox.get_console_ticket(vmid, node_hostname=node_hostname, generate_password=True)
    password = str(data.get("password") or data["ticket"])
    ticket_id = secrets.token_urlsafe(24)
    now = time.monotonic()
    with _pending_lock:
        for key in [k for k, p in _pending.items() if p.expires < now]:
            del _pending[key]
        _pending[ticket_id] = PendingConsole(
            owner=owner, node_id=str(node_id), node_hostname=node_hostname, vmid=int(vmid),
            port=str(data["port"]), ticket=str(data["ticket"]), expires=now + CONSOLE_TICKET_SECONDS,
        )
    return ticket_id, password


def take_console(ticket_id: str | None, *, owner: str) -> PendingConsole | None:
    """The minted console for this id, once only, only for its owner, only in time."""
    if not ticket_id:
        return None
    with _pending_lock:
        pending = _pending.pop(ticket_id, None)
    if pending is None or pending.owner != owner or pending.expires < time.monotonic():
        return None
    return pending


async def relay_console(
    websocket: WebSocket, *, node_id, vmid: int, label: str, minted: PendingConsole | None = None
) -> None:
    """Open the VM's Proxmox console with this app's stored login (a password
    or an API token) and pipe it to the student's browser. Also used by the
    Practice lab console (app/routes/practice.py), which passes a console
    already minted by mint_console() so the browser knows its VNC password."""
    proxmox = ProxmoxClient(str(node_id))
    if minted is not None:
        node_hostname, port, ticket = minted.node_hostname, minted.port, minted.ticket
    else:
        node_hostname = proxmox.discover_node_hostname()
        # Fresh ticket every connection — never cached.
        ticket_data = proxmox.get_console_ticket(vmid, node_hostname=node_hostname)
        port, ticket = ticket_data["port"], ticket_data["ticket"]

    await websocket.accept(subprotocol="binary" if "binary" in websocket.scope.get("subprotocols", []) else None)

    upstream_url = (
        f"wss://{proxmox.ssh_host}:8006"
        f"/api2/json/nodes/{node_hostname}/qemu/{vmid}/vncwebsocket"
        f"?port={port}&vncticket={quote(str(ticket), safe='')}"
    )

    try:
        async with websockets.connect(
            upstream_url,
            additional_headers=proxmox.websocket_auth_headers(),
            subprotocols=["binary"],
            # Pinned when the node has a fingerprint: checked inside the TLS
            # handshake, before the auth cookie and console ticket are sent.
            ssl=pinned_ssl_context(proxmox.tls_fingerprint),
        ) as upstream:
            await _relay(websocket, upstream)
    except Exception:
        LOG.exception("Console relay failed for %s", label)
        await websocket.close(code=1011)


async def _relay(client_ws: WebSocket, upstream_ws) -> None:
    async def client_to_upstream() -> None:
        try:
            while True:
                data = await client_ws.receive_bytes()
                await upstream_ws.send(data)
        except WebSocketDisconnect:
            pass

    async def upstream_to_client() -> None:
        try:
            async for message in upstream_ws:
                await client_ws.send_bytes(message)
        except websockets.exceptions.ConnectionClosed:
            pass

    await asyncio.gather(
        client_to_upstream(), upstream_to_client(), return_exceptions=True
    )
