# app/routes/practice.py
#
# Practice: hands-on VM labs (pack type "lab", migration 024). Labs are loaded
# through the Content library (app/routes/learn.py) from the labs repo.
#
# Lists the labs, shows a lab's instructions at each Dreyfus level, and runs
# a lab: Play queues a run, the Practice worker (runtime/practice_worker.py)
# builds it on a practice Proxmox server, the student works in the Kali
# console, answers the questions (app/services/practice/scoring.py: unlimited
# tries, a hint halves a task's points), and Stop (or the clock) removes it.
#
# Who may do what: anyone signed in sees the active labs and their
# instructions (like Learn). play:access is an event-scoped capability, so
# it is not used here: practice is outside events.

import os
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import SessionLocal, get_db
from app.models.learn import ContentPack
from app.models.practice import PracticeRun
from app.models.solve_profile import PRACTICE_RUN, SolveProfile
from app.routes.console_proxy import _get_current_user_ws, mint_console, relay_console, take_console
from runtime.proxmox_client import ProxmoxAPIError
from app.schemas.practice import (
    AnswerIn, AnswerOut, ConsoleTicketOut, HintIn, HintOut, LevelOut, PlayedOut, PracticeLabDetailOut, PracticeLabOut, RunOut,
    RunStartIn,
)
from app.services.practice.scoring import ScoreError, answer as check_answer, take_hint
from app.services.practice.environment import describe_level
from app.services.practice.lab import LEVEL_NAMES, OFFERED_LEVELS, hint_parts, render_for_player
from app.services.practice.solve_profile import profile_view
from app.services.practice.runs import (
    RunError, active_run, extend_run, now_utc, run_view, start_run, stop_run,
)

router = APIRouter(prefix="/api/practice", tags=["Practice"])

LAB = "lab"


# A finished try: it got going (the machines were ready) and it is over.
FINISHED = ("stopped", "error")


def _played(db: Session, user) -> dict[UUID, PlayedOut]:
    """{lab id: PlayedOut} from the student's own finished tries."""
    runs = (db.query(PracticeRun)
            .filter(PracticeRun.user_id == getattr(user, "id", None), PracticeRun.content_pack_id.isnot(None),
                    PracticeRun.state.in_(FINISHED), PracticeRun.ready_at.isnot(None))
            .order_by(PracticeRun.created_at.desc()).all())
    out: dict[UUID, PlayedOut] = {}
    for run in runs:
        known = out.get(run.content_pack_id)
        if known is None:
            # Newest first, so the first run seen is the last one played.
            out[run.content_pack_id] = PlayedOut(
                tries=1, last_score=run.score, last_level_name=LEVEL_NAMES.get(run.level, str(run.level)),
                last_played_at=run.stopped_at or run.created_at, best_score=run.score)
            continue
        known.tries += 1
        known.best_score = max(known.best_score, run.score)
    return out


def _lab_out(pack: ContentPack, played: Optional[PlayedOut] = None) -> PracticeLabOut:
    tasks = pack.items or []
    questions = [q for task in tasks for q in task.get("questions") or []]
    return PracticeLabOut(
        id=pack.id, key=pack.pack_key, title=pack.title, summary=pack.summary, version=pack.version,
        level=pack.level, minutes=pack.minutes, frameworks=pack.frameworks or [], tags=pack.tags or [],
        tasks=len(tasks), questions=len(questions), total_points=sum(q.get("points", 0) for q in questions),
        machines=len((pack.settings or {}).get("machines") or []),
        publisher=pack.publisher or "", authors=pack.authors or [], license=pack.license or "",
        released=pack.released, added_at=pack.created_at, updated_at=pack.loaded_at, played=played,
    )


@router.get("/labs", response_model=list[PracticeLabOut])
def list_labs(db: Session = Depends(get_db), user=Depends(get_current_user)):
    packs = (db.query(ContentPack).filter(ContentPack.type == LAB, ContentPack.active.is_(True))
             .order_by(ContentPack.title.asc()).all())
    played = _played(db, user)
    return [_lab_out(p, played.get(p.id)) for p in packs]


def _active_lab(db: Session, pack_id: UUID) -> ContentPack:
    pack = db.get(ContentPack, pack_id)
    if pack is None or pack.type != LAB or not pack.active:
        raise HTTPException(status_code=404, detail="No such lab")
    return pack


@router.get("/labs/{pack_id}", response_model=PracticeLabDetailOut)
def get_lab(pack_id: UUID, level: int = Query(1, ge=1, le=5),
            db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A lab's instructions at one level (1 Novice, 3 Competent, 5 Expert), addresses filled in.
    2 and 4 still show, for a run started before they were dropped."""
    pack = _active_lab(db, pack_id)
    settings = pack.settings or {}
    shown = render_for_player(settings, pack.items or [], level)
    hint_levels = set(settings.get("hint_levels") or [])
    return PracticeLabDetailOut(
        **_lab_out(pack, _played(db, user).get(pack.id)).model_dump(),
        levels=[LevelOut(level=n, name=LEVEL_NAMES[n],
                         hints=n in hint_levels and any(hint_parts(task, n) for task in pack.items or []),
                         environment=describe_level(settings.get("environment"), n)) for n in OFFERED_LEVELS],
        shown_level=level, level_name=shown["level_name"], objective=shown["objective"], intro=shown["intro"],
        environment=shown["environment"], lab_machines=shown["machines"], lab_tasks=shown["tasks"], changes=pack.changes or [],
    )


# -- runs -----------------------------------------------------------------------


def _own_run(db: Session, run_id: UUID, user) -> PracticeRun:
    """A student only ever sees their own runs."""
    run = db.get(PracticeRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such lab run")
    return run


def _fail(error: RunError):
    raise HTTPException(status_code=error.status, detail=error.message)


@router.post("/labs/{pack_id}/runs", response_model=RunOut, status_code=status.HTTP_201_CREATED)
def play(pack_id: UUID, body: RunStartIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Play: queue a run of this lab at the chosen level. One lab at a time."""
    pack = _active_lab(db, pack_id)
    try:
        run = start_run(db, user, pack, body.level)
    except RunError as e:
        _fail(e)
    db.commit()
    return run_view(db, run)


@router.get("/labs/{pack_id}/my-runs", response_model=list[RunOut])
def my_runs(pack_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The student's own finished runs of this lab that got going, newest first (at most 20):
    their results page. Never anyone else's."""
    runs = (db.query(PracticeRun)
            .filter(PracticeRun.user_id == user.id, PracticeRun.content_pack_id == pack_id,
                    PracticeRun.state.in_(("stopped", "error")), PracticeRun.ready_at.isnot(None))
            .order_by(PracticeRun.created_at.desc()).limit(20).all())
    return [run_view(db, run) for run in runs]


@router.get("/runs/current", response_model=Optional[RunOut])
def current_run(db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The student's lab that is not over yet, or null."""
    run = active_run(db, user.id)
    return None if run is None else run_view(db, run)


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return run_view(db, _own_run(db, run_id, user))


def run_profile(db: Session, run: PracticeRun) -> Optional[SolveProfile]:
    return (db.query(SolveProfile)
            .filter(SolveProfile.subject_kind == PRACTICE_RUN, SolveProfile.subject_id == run.id).first())


def capture_response(run: PracticeRun, profile: Optional[SolveProfile]) -> FileResponse:
    if profile is None or not profile.capture_path or not os.path.isfile(profile.capture_path):
        raise HTTPException(status_code=404, detail="No capture for this run (they are kept 7 days)")
    return FileResponse(profile.capture_path, media_type="application/vnd.tcpdump.pcap",
                        filename=f"{run.pack_key}-{run.created_at:%Y%m%d-%H%M}.pcap")


@router.get("/runs/{run_id}/profile")
def get_profile(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """What the lab sensor saw during the student's own run (null until the run is over).
    It describes how the lab was played; it is never part of the score."""
    run = _own_run(db, run_id, user)
    profile = run_profile(db, run)
    return None if profile is None else profile_view(profile, for_teacher=False)


@router.get("/runs/{run_id}/capture.pcap")
def get_capture(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """The student's own run's traffic, for Wireshark. Kept 7 days."""
    run = _own_run(db, run_id, user)
    return capture_response(run, run_profile(db, run))


@router.post("/runs/{run_id}/extend", response_model=RunOut)
def extend(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """30 more minutes, once per run."""
    run = _own_run(db, run_id, user)
    try:
        extend_run(db, run)
    except RunError as e:
        _fail(e)
    db.commit()
    return run_view(db, run)


@router.post("/runs/{run_id}/stop", response_model=RunOut)
def stop(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Stop: the lab's machines are destroyed. Stopping an ended run changes nothing."""
    run = _own_run(db, run_id, user)
    stop_run(db, run, reason="student")
    db.commit()
    return run_view(db, run)


def _locked_own_run(db: Session, run_id: UUID, user) -> PracticeRun:
    """The student's run, locked until commit: two quick answers cannot both count."""
    run = db.get(PracticeRun, run_id, with_for_update=True)
    if run is None or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such lab run")
    return run


@router.post("/runs/{run_id}/answers", response_model=AnswerOut)
def answer(run_id: UUID, body: AnswerIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Check one answer (or flag). Unlimited tries; a right answer counts once."""
    run = _locked_own_run(db, run_id, user)
    try:
        out = check_answer(db, run, body.question, body.answer, now_utc())
    except ScoreError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    db.commit()
    return out


@router.post("/runs/{run_id}/hints", response_model=HintOut)
def hint(run_id: UUID, body: HintIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Show a task's hint. The first time, its unanswered questions drop to half points."""
    run = _locked_own_run(db, run_id, user)
    try:
        out = take_hint(db, run, body.task, now_utc())
    except ScoreError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    db.commit()
    return out


def _attacker_vmid(run: PracticeRun) -> Optional[int]:
    attacker = next((m["id"] for m in run.plan.get("machines") or [] if m.get("role") == "attacker"), None)
    vmid = (run.vmids or {}).get(attacker) if attacker else None
    return int(vmid) if vmid is not None else None


def _console_owner(run_id: UUID, user_id) -> str:
    return f"practice:{run_id}:{user_id}"


@router.post("/runs/{run_id}/console", response_model=ConsoleTicketOut)
def open_console(run_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """Step 1 of the Kali screen: ask Proxmox for a console and give the browser
    its one-time VNC password and the socket to open (within a minute, once).
    Only the run's own student, only while it runs, only the attacker machine:
    targets are reached from Kali, like a real test."""
    run = _own_run(db, run_id, user)
    if run.state != "running" or run.node_id is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This lab is not running.")
    vmid = _attacker_vmid(run)
    if vmid is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This lab has no Kali machine.")
    try:
        ticket_id, password = mint_console(node_id=run.node_id, vmid=vmid, owner=_console_owner(run.id, user.id))
    except ProxmoxAPIError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The practice server refused the console: {exc}")
    return ConsoleTicketOut(
        ws_path=f"/api/practice/runs/{run_id}/console/socket?ticket={ticket_id}", password=password,
    )


@router.websocket("/runs/{run_id}/console/socket")
async def console(websocket: WebSocket, run_id: UUID, ticket: Optional[str] = None) -> None:
    """Step 2: the console itself (noVNC), relayed through this app. Needs the
    ticket from step 1. The database session is closed before the relay
    starts: a console can stay open for an hour, and a class of them must not
    hold the connection pool."""
    minted = None
    with SessionLocal() as db:
        user = _get_current_user_ws(websocket, db)
        run = db.get(PracticeRun, run_id) if user is not None else None
        if user is None:
            code = 4401
        elif run is None or run.user_id != user.id:
            code = 4404
        elif run.state != "running" or run.node_id is None:
            code = 4409
        else:
            minted = take_console(ticket, owner=_console_owner(run.id, user.id))
            vmid = _attacker_vmid(run)
            node_id = run.node_id
            code = 0 if minted is not None and minted.vmid == vmid else 4403
    if code:
        await websocket.close(code=code)
        return
    await relay_console(websocket, node_id=node_id, vmid=minted.vmid, label=f"practice run {run_id}", minted=minted)
