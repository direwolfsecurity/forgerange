# app/routes/operations.py
#
# Range > Running now and Range > Logs (platform admin only).
#
# Running now: every practice lab and range session that is not over yet,
# who is in it, on which server, plus each server's lab count against its
# limit. CPU, memory and disk come from the existing host read
# (GET /api/infrastructure/nodes/{id}/host), one call per server card.
# A teacher can stop a lab, give it 30 more minutes, stop every lab on a
# server, and open its Kali screen.
#
# Logs: one list made of three sources, newest first:
#   lab      practice_runs: one line per lab run, with how it ended
#   session  session_events: the range session timeline
#   admin    admin_events (migration 028): what admins did and how it went
# Filters by time, kind, server, handle and failed only; CSV download.

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.policies import assert_can_operate_range
from app.core.security import get_current_user
from app.db import SessionLocal, get_db
from app.models import ProxmoxNode, User
from app.models.practice import ACTIVE_STATES, PracticeRun
from app.routes.console_proxy import _get_current_user_ws, mint_console, relay_console, take_console
from app.services.operations.admin_log import log_admin
from app.services.practice.environment import describe_run
from app.services.practice.runs import EXTEND_MINUTES, now_utc, stop_run
from app.services.practice.scoring import run_tasks, teacher_summary
from app.services.practice.solve_profile import profile_line, profile_view
from app.models.solve_profile import PRACTICE_RUN, SolveProfile
from app.routes.practice import capture_response, run_profile
from runtime.proxmox_client import ProxmoxAPIError

router = APIRouter(prefix="/api/operations", tags=["Operations"])

SESSION_ACTIVE = ("queued", "starting", "running", "stopping")
FAILED_REASONS = ("failed", "worker")
LOG_LIMIT = 1000
STOP_WORDS = {
    "student": "Stopped by the student", "timeout": "Time ran out", "admin": "Stopped by a teacher",
    "failed": "Could not start", "worker": "Stopped by the lab service",
}


def _platform_admin(user=Depends(get_current_user)):
    assert_can_operate_range(user)
    return user


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value is not None else None


# -- Running now ---------------------------------------------------------------------


def _machines(run: PracticeRun) -> list[dict]:
    vmids = run.vmids or {}
    out = []
    for machine in (run.plan or {}).get("machines") or []:
        vmid = vmids.get(machine.get("id"))
        out.append({"id": machine.get("id"), "role": machine.get("role") or "",
                    "vmid": int(vmid) if vmid is not None else None})
    return out


def _lab_row(db: Session, run: PracticeRun, handle: str, server: Optional[str]) -> dict:
    return {
        **teacher_summary(run, run_tasks(db, run)),
        "id": str(run.id), "handle": handle, "lab": run.title, "level": run.level, "state": run.state,
        # With the port a student is looking for, so the teacher can help.
        "environment": describe_run(run.plan, for_teacher=True),
        "server": server, "node_id": str(run.node_id) if run.node_id else None, "bridge": run.bridge,
        "machines": _machines(run), "progress": run.progress,
        "created_at": _iso(run.created_at), "ready_at": _iso(run.ready_at), "expires_at": _iso(run.expires_at),
        "extended": run.extended, "stop_requested": run.stop_reason is not None,
    }


@router.get("/running", dependencies=[Depends(_platform_admin)])
def running(db: Session = Depends(get_db)):
    """Everything that is not over yet, and how full each server is."""
    rows = (db.query(PracticeRun, User.username, ProxmoxNode.name)
            .join(User, User.id == PracticeRun.user_id)
            .outerjoin(ProxmoxNode, ProxmoxNode.id == PracticeRun.node_id)
            .filter(PracticeRun.state.in_(ACTIVE_STATES))
            .order_by(PracticeRun.created_at.asc()).all())
    labs = [_lab_row(db, run, handle, server) for run, handle, server in rows]

    sessions = db.execute(text("""
        SELECT s.id, s.state, s.created_at, s.started_at, e.name AS experience, n.name AS server,
               s.proxmox_node_id AS node_id,
               COALESCE(u.username, t.name, p.type) AS handle
          FROM forgerange.experience_sessions s
          JOIN forgerange.experiences e ON e.id = s.experience_id
          JOIN forgerange.participants p ON p.id = s.participant_id
          LEFT JOIN forgerange.users u ON u.id = p.user_id
          LEFT JOIN forgerange.teams t ON t.id = p.team_id
          LEFT JOIN forgerange.proxmox_nodes n ON n.id = s.proxmox_node_id
         WHERE s.state = ANY(:active)
         ORDER BY s.created_at
    """), {"active": list(SESSION_ACTIVE)}).mappings().all()

    servers = []
    for node in db.query(ProxmoxNode).order_by(ProxmoxNode.name.asc()).all():
        mine = [lab for lab in labs if lab["node_id"] == str(node.id)]
        servers.append({
            "id": str(node.id), "name": node.name, "ip": node.ip_address, "role": node.role,
            "practice": bool(node.practice_labs),
            "labs_running": sum(1 for lab in mine if lab["state"] == "running"),
            "labs_starting": sum(1 for lab in mine if lab["state"] == "starting"),
            "labs_stopping": sum(1 for lab in mine if lab["state"] == "stopping"),
            "max_labs": node.practice_max_labs, "bridges": node.practice_bridge_count,
            "sessions": sum(1 for s in sessions if s["node_id"] == node.id),
            "max_sessions": node.max_concurrent_sessions,
        })

    return {
        "at": _iso(now_utc()),
        "servers": servers,
        "labs": labs,
        "queued_labs": sum(1 for lab in labs if lab["state"] == "queued"),
        "sessions": [{
            "id": str(s["id"]), "handle": s["handle"], "experience": s["experience"], "state": s["state"],
            "server": s["server"], "node_id": str(s["node_id"]) if s["node_id"] else None,
            "created_at": _iso(s["created_at"]), "started_at": _iso(s["started_at"]),
        } for s in sessions],
    }


def _run_for_admin(db: Session, run_id: UUID) -> PracticeRun:
    run = db.get(PracticeRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such lab run")
    return run


def _names(db: Session, run: PracticeRun) -> tuple[str, Optional[str]]:
    user = db.get(User, run.user_id)
    node = db.get(ProxmoxNode, run.node_id) if run.node_id else None
    return (user.username if user else "?"), (node.name if node else None)


@router.post("/labs/{run_id}/stop")
def admin_stop(run_id: UUID, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """A teacher stops a student's lab: its machines are destroyed."""
    run = _run_for_admin(db, run_id)
    if run.state not in ACTIVE_STATES:
        raise HTTPException(status.HTTP_409_CONFLICT, "This lab is already over.")
    handle, server = _names(db, run)
    stop_run(db, run, reason="admin")
    log_admin(db, actor_id=user.id, kind="lab.stop", server=server, target=handle,
              detail=f"Stopped {run.title} (level {run.level})")
    db.commit()
    return _lab_row(db, run, handle, server)


@router.post("/labs/{run_id}/extend")
def admin_extend(run_id: UUID, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """A teacher gives a running lab 30 more minutes. Unlike the student's own
    button, a teacher can do this more than once."""
    run = _run_for_admin(db, run_id)
    if run.state != "running" or run.expires_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a running lab can get more time.")
    handle, server = _names(db, run)
    run.expires_at = run.expires_at + timedelta(minutes=EXTEND_MINUTES)
    run.extended = True
    log_admin(db, actor_id=user.id, kind="lab.extend", server=server, target=handle,
              detail=f"{run.title}: {EXTEND_MINUTES} more minutes")
    db.commit()
    return _lab_row(db, run, handle, server)


@router.post("/servers/{node_id}/stop-labs")
def admin_stop_server(node_id: UUID, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """Stop every lab on one server (and every lab still waiting for it)."""
    node = db.get(ProxmoxNode, node_id)
    if node is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such server")
    runs = (db.query(PracticeRun)
            .filter(PracticeRun.node_id == node_id, PracticeRun.state.in_(ACTIVE_STATES)).all())
    for run in runs:
        stop_run(db, run, reason="admin")
    log_admin(db, actor_id=user.id, kind="server.stop_labs", server=node.name, target=node.ip_address,
              detail=f"Stopped {len(runs)} lab(s)")
    db.commit()
    return {"stopped": len(runs)}


def _console_owner(run_id, user_id) -> str:
    return f"admin-practice:{run_id}:{user_id}"


def _attacker_vmid(run: PracticeRun) -> Optional[int]:
    attacker = next((m["id"] for m in (run.plan or {}).get("machines") or [] if m.get("role") == "attacker"), None)
    vmid = (run.vmids or {}).get(attacker) if attacker else None
    return int(vmid) if vmid is not None else None


@router.post("/labs/{run_id}/console")
def admin_console(run_id: UUID, db: Session = Depends(get_db), user=Depends(_platform_admin)):
    """A teacher opens a running lab's Kali screen (to help, or to check).
    The student's own screen stays connected."""
    run = _run_for_admin(db, run_id)
    if run.state != "running" or run.node_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This lab is not running.")
    vmid = _attacker_vmid(run)
    if vmid is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This lab has no Kali machine.")
    try:
        ticket_id, password = mint_console(node_id=run.node_id, vmid=vmid, owner=_console_owner(run.id, user.id))
    except ProxmoxAPIError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The practice server refused the console: {exc}")
    handle, server = _names(db, run)
    log_admin(db, actor_id=user.id, kind="lab.console", server=server, target=handle,
              detail=f"Opened the Kali screen of {run.title}")
    db.commit()
    return {"ws_path": f"/api/operations/labs/{run_id}/console/socket?ticket={ticket_id}", "password": password}


@router.websocket("/labs/{run_id}/console/socket")
async def admin_console_socket(websocket: WebSocket, run_id: UUID, ticket: Optional[str] = None) -> None:
    minted = None
    with SessionLocal() as db:
        user = _get_current_user_ws(websocket, db)
        run = db.get(PracticeRun, run_id) if user is not None else None
        try:
            if user is not None:
                assert_can_operate_range(user)
        except HTTPException:
            user = None
        if user is None:
            code = 4401
        elif run is None:
            code = 4404
        elif run.state != "running" or run.node_id is None:
            code = 4409
        else:
            minted = take_console(ticket, owner=_console_owner(run.id, user.id))
            node_id = run.node_id
            code = 0 if minted is not None and minted.vmid == _attacker_vmid(run) else 4403
    if code:
        await websocket.close(code=code)
        return
    await relay_console(websocket, node_id=node_id, vmid=minted.vmid, label=f"admin console of run {run_id}",
                        minted=minted)


# -- Logs ------------------------------------------------------------------------------

Kind = Literal["lab", "session", "admin"]


def _lab_lines(db: Session, since: datetime) -> list[dict]:
    rows = (db.query(PracticeRun, User.username, ProxmoxNode.name)
            .join(User, User.id == PracticeRun.user_id)
            .outerjoin(ProxmoxNode, ProxmoxNode.id == PracticeRun.node_id)
            .filter(PracticeRun.created_at >= since)
            .order_by(PracticeRun.created_at.desc()).limit(LOG_LIMIT).all())
    profiles = {p.subject_id: p for p in db.query(SolveProfile).filter(
        SolveProfile.subject_kind == PRACTICE_RUN,
        SolveProfile.subject_id.in_([run.id for run, _, _ in rows])).all()} if rows else {}
    lines = []
    for run, handle, server in rows:
        failed = run.stop_reason in FAILED_REASONS or run.state == "error"
        if failed:
            detail = run.error or "Could not start"
        elif run.state in ACTIVE_STATES:
            detail = run.progress or run.state.capitalize()
        else:
            detail = STOP_WORDS.get(run.stop_reason or "", "Ended")
            if run.ready_at and run.stopped_at:
                detail += f" after {max(1, round((run.stopped_at - run.ready_at).total_seconds() / 60))} min"
        summary = teacher_summary(run, run_tasks(db, run)) if run.ready_at is not None else None
        if summary is not None:
            if summary["total_points"]:
                detail += (f" · score {summary['score']} of {summary['total_points']},"
                           f" {summary['answered']} of {summary['questions']} right")
                if summary["hints"]:
                    detail += f", {summary['hints']} hint{'s' if summary['hints'] != 1 else ''}"
        if (run.plan or {}).get("environment"):
            detail += f" · {describe_run(run.plan, for_teacher=True)}"
        profile = profiles.get(run.id)
        seen = profile_line(profile) if profile is not None else ""
        if seen:
            detail += f" · {seen}"
        lines.append({
            "id": f"lab:{run.id}", "at": _iso(run.created_at), "kind": "lab",
            "what": f"{run.title} · level {run.level}", "handle": handle, "server": server,
            "where": run.bridge, "state": run.state, "ok": not failed, "detail": detail,
            "score": summary["score"] if summary else None,
            "total_points": summary["total_points"] if summary else None,
            "profile": profile_view(profile, for_teacher=True) if profile is not None else None,
            "run_id": str(run.id),
        })
    return lines


SESSION_WORDS = {
    "started": "Started", "provisioned": "Machines built", "marked_done": "Marked done", "stopped": "Stopped",
    "error": "Error", "guest_ready": "Machine ready", "guest_not_ready": "Machine not ready",
    "transform_applied": "Change applied", "transform_failed": "Change failed", "framing_applied": "Level set",
}


def _session_lines(db: Session, since: datetime) -> list[dict]:
    rows = db.execute(text("""
        SELECT ev.id, ev.occurred_at, ev.event_type, ev.actor_type, ev.metadata_json,
               e.name AS experience, n.name AS server, s.state,
               COALESCE(u.username, t.name, p.type) AS handle
          FROM forgerange.session_events ev
          JOIN forgerange.experience_sessions s ON s.id = ev.session_id
          JOIN forgerange.experiences e ON e.id = s.experience_id
          JOIN forgerange.participants p ON p.id = s.participant_id
          LEFT JOIN forgerange.users u ON u.id = p.user_id
          LEFT JOIN forgerange.teams t ON t.id = p.team_id
          LEFT JOIN forgerange.proxmox_nodes n ON n.id = s.proxmox_node_id
         WHERE ev.occurred_at >= :since
         ORDER BY ev.occurred_at DESC
         LIMIT :limit
    """), {"since": since, "limit": LOG_LIMIT}).mappings().all()
    lines = []
    for r in rows:
        meta = r["metadata_json"] or {}
        message = meta.get("error") or meta.get("message") or meta.get("reason") or ""
        detail = SESSION_WORDS.get(r["event_type"], r["event_type"])
        if r["actor_type"] and r["actor_type"] != "system":
            detail += f" ({r['actor_type']})"
        if message:
            detail += f": {str(message)[:300]}"
        lines.append({
            "id": f"session:{r['id']}", "at": _iso(r["occurred_at"]), "kind": "session",
            "what": r["experience"], "handle": r["handle"], "server": r["server"], "where": None,
            "state": r["state"], "ok": r["event_type"] not in ("error", "guest_not_ready", "transform_failed"),
            "detail": detail,
        })
    return lines


ADMIN_WORDS = {
    "lab.stop": "Stopped a lab", "lab.extend": "Gave a lab more time", "lab.console": "Opened a lab's Kali screen",
    "server.add": "Added a server", "server.edit": "Changed a server", "server.remove": "Removed a server",
    "server.setup": "Set up a server",
    "server.downloads": "Started downloads on a server", "server.stop_labs": "Stopped all labs on a server",
    "server.check": "Checked a server's permissions", "server.lockdown": "Locked down a server",
    "server.one_login": "Changed one login on a server",
    "server.open_as_instructor": "Opened a team's server as instructor",
    "login.blocked": "Too many wrong passwords", "login.phone_code": "Changed a phone code",
    "backup.connect": "Connected the backup server", "backup.forget": "Forgot the backup server",
}


def _admin_lines(db: Session, since: datetime) -> list[dict]:
    rows = db.execute(text("""
        SELECT a.id, a.at, a.kind, a.server, a.target, a.ok, a.detail, u.username AS actor
          FROM forgerange.admin_events a
          LEFT JOIN forgerange.users u ON u.id = a.actor_id
         WHERE a.at >= :since
         ORDER BY a.at DESC
         LIMIT :limit
    """), {"since": since, "limit": LOG_LIMIT}).mappings().all()
    return [{
        "id": f"admin:{r['id']}", "at": _iso(r["at"]), "kind": "admin",
        "what": ADMIN_WORDS.get(r["kind"], r["kind"]), "handle": r["actor"], "server": r["server"],
        "where": r["target"], "state": None, "ok": bool(r["ok"]), "detail": r["detail"],
    } for r in rows]


def log_lines(db: Session, *, hours: int, kind: Optional[str] = None, server: Optional[str] = None,
              handle: Optional[str] = None, failed: bool = False) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    lines: list[dict] = []
    if kind in (None, "lab"):
        lines += _lab_lines(db, since)
    if kind in (None, "session"):
        lines += _session_lines(db, since)
    if kind in (None, "admin"):
        lines += _admin_lines(db, since)
    if server:
        lines = [line for line in lines if (line["server"] or "") == server]
    if handle:
        wanted = handle.strip().lower()
        lines = [line for line in lines if wanted in (line["handle"] or "").lower()]
    if failed:
        lines = [line for line in lines if not line["ok"]]
    lines.sort(key=lambda line: line["at"] or "", reverse=True)
    return lines[:LOG_LIMIT]


def _cell(value) -> str:
    """Spreadsheets run text that starts with = + - @ as a formula: not here."""
    shown = "" if value is None else str(value)
    return "'" + shown if shown[:1] in ("=", "+", "-", "@") else shown


CSV_COLUMNS = ["at", "kind", "what", "handle", "server", "where", "state", "ok", "score", "total_points", "detail"]


@router.get("/labs/{run_id}/profile", dependencies=[Depends(_platform_admin)])
def lab_profile(run_id: UUID, db: Session = Depends(get_db)):
    """What the lab sensor saw during a run, with the contradiction flag (teachers only)."""
    run = db.get(PracticeRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="No such lab run")
    profile = run_profile(db, run)
    return None if profile is None else profile_view(profile, for_teacher=True)


@router.get("/labs/{run_id}/capture.pcap", dependencies=[Depends(_platform_admin)])
def lab_capture(run_id: UUID, db: Session = Depends(get_db)):
    run = db.get(PracticeRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="No such lab run")
    return capture_response(run, run_profile(db, run))


@router.get("/log", dependencies=[Depends(_platform_admin)])
def get_log(
    hours: int = Query(24, ge=1, le=24 * 90),
    kind: Optional[Kind] = None,
    server: Optional[str] = None,
    handle: Optional[str] = None,
    failed: bool = False,
    format: Literal["json", "csv"] = "json",
    db: Session = Depends(get_db),
):
    lines = log_lines(db, hours=hours, kind=kind, server=server, handle=handle, failed=failed)
    if format == "json":
        return {"lines": lines, "limit": LOG_LIMIT}
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CSV_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for line in lines:
        writer.writerow({k: _cell(line.get(k)) for k in CSV_COLUMNS})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="forgerange-log-{stamp}.csv"'})
