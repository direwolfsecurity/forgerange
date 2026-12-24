# app/services/practice/runs.py
#
# A student's run of a lab (migration 025), from the API side: Play, extend,
# stop, and what the student may see. The worker (runtime/practice_worker.py)
# does the Proxmox side and moves runs through their states:
#
#   queued -> starting -> running -> stopping -> stopped
#                     \-> stopping (failed) -> error
#
# Flags are made here, at Play, one fresh value per flag per run, and kept
# only in practice_runs.flags: never sent to the browser.

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.learn import ContentPack
from app.models.practice import ACTIVE_STATES, LearningStatement, PracticeRun
from app.models.proxmox_node import ProxmoxNode
from app.services.practice.environment import describe_run, resolve, statement_context
from app.services.practice.lab import LEVEL_NAMES, OFFERED_LEVELS, machines_for_player
from app.services.practice.scoring import progress

LAB_MINUTES = 60
EXTEND_MINUTES = 30

# xAPI verbs (ADL). The LRS sees the student's handle, never a real name.
VERB_LAUNCHED = "http://adlnet.gov/expapi/verbs/launched"
VERB_TERMINATED = "http://adlnet.gov/expapi/verbs/terminated"


class RunError(Exception):
    """Something the student asked for cannot be done. status is the HTTP status."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def make_flag() -> str:
    return "DW{" + secrets.token_hex(8) + "}"


def active_run(db: Session, user_id) -> PracticeRun | None:
    return (db.query(PracticeRun)
            .filter(PracticeRun.user_id == user_id, PracticeRun.state.in_(ACTIVE_STATES))
            .first())


def practice_servers(db: Session) -> int:
    return db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).count()


def start_run(db: Session, user, pack: ContentPack, level: int) -> PracticeRun:
    if level not in OFFERED_LEVELS:
        names = ", ".join(LEVEL_NAMES[n] for n in OFFERED_LEVELS)
        raise RunError(422, f"Pick one of these levels: {names}.")
    if active_run(db, user.id) is not None:
        raise RunError(409, "You already have a lab going. Stop it first.")
    if practice_servers(db) == 0:
        raise RunError(503, "No practice server is set up yet. Ask your teacher.")
    settings = pack.settings or {}
    flags = {step["id"]: make_flag() for step in settings.get("setup") or [] if step.get("do") == "flag"}
    run = PracticeRun(
        user_id=user.id, content_pack_id=pack.id, pack_key=pack.pack_key, pack_version=pack.version,
        title=pack.title, level=level, state="queued", minutes=LAB_MINUTES, flags=flags,
        # The questions (with their right answers) and hint levels are copied
        # too, so a new version of the lab loaded mid-run changes nothing.
        plan={"machines": settings.get("machines") or [], "setup": settings.get("setup") or [],
              "tasks": list(pack.items or []), "hint_levels": list(settings.get("hint_levels") or []),
              # What this run is up against: the port and the other machines are picked now.
              "environment": resolve(settings.get("environment"), level)},
        progress="Waiting for a free spot",
    )
    db.add(run)
    db.flush()
    return run


def extend_run(db: Session, run: PracticeRun) -> PracticeRun:
    if run.state != "running" or run.expires_at is None:
        raise RunError(409, "Only a running lab can get more time.")
    if run.extended:
        raise RunError(409, "This lab already got its extra time.")
    run.expires_at = run.expires_at + timedelta(minutes=EXTEND_MINUTES)
    run.extended = True
    db.flush()
    return run


def stop_run(db: Session, run: PracticeRun, reason: str = "student") -> PracticeRun:
    """Ask for a run to end. A queued run ends at once (nothing was built).
    A starting run ends as soon as the worker has finished building it."""
    if run.state == "queued":
        run.state = "stopped"
        run.stop_reason = reason
        run.stopped_at = now_utc()
        run.progress = "Stopped"
    elif run.state == "starting":
        run.stop_reason = reason
        run.progress = "Stopping as soon as it has started"
    elif run.state == "running":
        run.state = "stopping"
        run.stop_reason = reason
        run.progress = "Removing the lab"
    db.flush()
    return run


def record(db: Session, *, user_id, verb: str, run: PracticeRun, result: dict | None = None,
           extra: dict | None = None) -> LearningStatement:
    context = {"level": run.level, "level_name": LEVEL_NAMES[run.level], "pack_version": run.pack_version,
               **statement_context(run.plan)}
    context.update(extra or {})
    statement = LearningStatement(
        user_id=user_id, verb=verb, object_id=f"lab:{run.pack_key}", object_name=run.title,
        result=result, context=context, practice_run_id=run.id,
    )
    db.add(statement)
    db.flush()
    return statement


def queue_position(db: Session, run: PracticeRun) -> int | None:
    if run.state != "queued":
        return None
    ahead = (db.query(func.count(PracticeRun.id))
             .filter(PracticeRun.state == "queued", PracticeRun.created_at < run.created_at).scalar())
    return int(ahead or 0) + 1


def run_view(db: Session, run: PracticeRun, now: datetime | None = None) -> dict:
    """What the student sees. Never the plan, flags, node, VMIDs or error detail."""
    now = now or now_utc()
    seconds_left = None
    if run.state == "running" and run.expires_at is not None:
        seconds_left = max(0, int((run.expires_at - now).total_seconds()))
    failed = run.state == "error" or (run.stop_reason == "failed")
    return {
        "id": run.id, "lab_id": run.content_pack_id, "title": run.title, "level": run.level,
        "level_name": LEVEL_NAMES[run.level], "state": run.state, "progress": run.progress,
        "failed": failed, "stop_reason": run.stop_reason,
        "queue_position": queue_position(db, run),
        "created_at": run.created_at, "ready_at": run.ready_at, "expires_at": run.expires_at,
        "stopped_at": run.stopped_at, "seconds_left": seconds_left,
        "extended": run.extended, "can_extend": run.state == "running" and not run.extended,
        "console": run.state == "running",
        "environment": describe_run(run.plan),
        "machines": machines_for_player(run.plan.get("machines") or [], run.plan.get("environment"), run.level),
        **progress(db, run),
    }
