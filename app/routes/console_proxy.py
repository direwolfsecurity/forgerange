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


async def relay_console(websocket: WebSocket, *, node_id, vmid: int, label: str) -> None:
    """Open the VM's Proxmox console with this app's stored login (a password
    or an API token) and pipe it to the student's browser. Also used by the
    Practice lab console (app/routes/practice.py)."""
    proxmox = ProxmoxClient(str(node_id))
    node_hostname = proxmox.discover_node_hostname()

    # Fresh ticket every connection — never cached.
    ticket_data = proxmox.get_console_ticket(vmid, node_hostname=node_hostname)

    await websocket.accept()

    upstream_url = (
        f"wss://{proxmox.ssh_host}:8006"
        f"/api2/json/nodes/{node_hostname}/qemu/{vmid}/vncwebsocket"
        f"?port={ticket_data['port']}&vncticket={quote(str(ticket_data['ticket']), safe='')}"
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
