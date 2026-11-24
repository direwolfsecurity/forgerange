# app/routes/sessions.py

from __future__ import annotations

import logging
import os
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.policies import assert_can_play, assert_has_capability
from app.core.security import get_current_user, is_super_admin
from app.db import get_db
from app.models import Experience, Participant, User
from app.services.anchor_play import ensure_session_flags
from app.services.experience_profile import DescriptorError
from app.services.session_framing import (
    Assignment,
    FramingConflict,
    choose_framing,
    load_descriptors,
)

from runtime.allocate_session import DEFAULT_NODE_ID
from runtime.transform_engine import check_feasible
from runtime.evidence.sink import HttpEvidenceSink
from runtime.proxmox_client import ProxmoxClient
from runtime.session_allocator import AllocationConflictError
from runtime.session_completion import SessionNotFoundError, complete_session
from runtime.uow import RuntimeUnitOfWork

router = APIRouter(prefix="/api/sessions", tags=["Sessions"])


def _resolve_participant(db: Session, current_user: User) -> Participant | None:
    return (
        db.query(Participant)
        .filter(Participant.type == "user", Participant.user_id == current_user.id)
        .first()
    )


def _can_view_session(
    db: Session,
    current_user: User,
    *,
    owning_participant_id: UUID,
    experience: Experience,
) -> bool:
    if is_super_admin(current_user):
        return True

    participant = _resolve_participant(db, current_user)
    if participant is not None and participant.id == owning_participant_id:
        return True

    return _instructor_can_view_session(
        db,
        current_user,
        owning_participant_id=owning_participant_id,
        experience=experience,
    )


def _is_session_owner(
    db: Session, current_user: User, *, owning_participant_id: UUID
) -> bool:
    participant = _resolve_participant(db, current_user)
    return participant is not None and participant.id == owning_participant_id


def _instructor_can_view_session(
    db: Session,
    current_user: User,
    *,
    owning_participant_id: UUID,
    experience: Experience,
) -> bool:
    """
    The staff half of _can_view_session: super_admin, or content:read /
    content:write scoped to the experience's org. Ownership does NOT pass
    this; it is what separates what an instructor may see (a session's flags,
    contradiction detail) from what the owning player may.
    """
    if is_super_admin(current_user):
        return True

    # Instructor-in-org: content:read/content:write.
    #
    # Org-owned experience: scoped to the experience's org
    # (assert_has_capability rejects a caller from another org).
    #
    # Global experience (org_id is None): there is no experience org to
    # check, so the session is scoped by whose it is. The caller must be in
    # the same org as the session's participant. Without this, a None org_id
    # skipped the org check altogether and an instructor in any org could
    # open any session on a global experience.
    scope_org_id = experience.org_id
    if scope_org_id is None:
        owner_org_id = _participant_org_id(db, owning_participant_id)
        if owner_org_id is None or owner_org_id != current_user.org_id:
            return False
        scope_org_id = owner_org_id

    for capability in ("content:read", "content:write"):
        try:
            assert_has_capability(
                user=current_user,
                capability=capability,
                org_id=scope_org_id,
                experience_id=experience.id,
            )
            return True
        except HTTPException:
            continue

    return False


def _participant_org_id(db: Session, participant_id: UUID) -> UUID | None:
    """
    The org a participant belongs to. participants.org_id is not filled in
    for user participants today, so fall back to the linked user's org.
    """
    participant = db.get(Participant, participant_id)
    if participant is None:
        return None
    if participant.org_id is not None:
        return participant.org_id
    if participant.user_id is not None:
        user = db.get(User, participant.user_id)
        if user is not None:
            return user.org_id
    return None


class SessionStartIn(BaseModel):
    experience_id: UUID
    # Only for an experience with a difficulty profile. Chosen by the player
    # here, unless their instructor assigned them (then these must match or be
    # omitted). Defaults: offensive, novice.
    perspective: Optional[str] = None
    level: Optional[str] = None


class SessionStartOut(BaseModel):
    session_id: UUID
    state: str
    queue_position: int


class VMProgressOut(BaseModel):
    role: str
    provision_state: str


class ConsoleInfoOut(BaseModel):
    ws_path: str
    hint: str


class SessionStatusOut(BaseModel):
    session_id: UUID
    state: str
    queue_position: Optional[int] = None
    vm_progress: Optional[list[VMProgressOut]] = None
    console: Optional[ConsoleInfoOut] = None


def _framing_for_start(
    db: Session, experience: Experience, participant: Participant, body: SessionStartIn
) -> dict | None:
    """What this session will run at, ready to record; None if the experience has
    no difficulty profile (then it behaves exactly as before)."""
    key = (experience.metadata_json or {}).get("profile")
    if not key:
        if body.perspective or body.level:
            raise HTTPException(
                status_code=422,
                detail="This experience has no difficulty profile; level and perspective cannot be chosen.",
            )
        return None

    try:
        profile, scales = load_descriptors(key)
    except DescriptorError:
        logging.getLogger(__name__).exception(
            "experience %s points at an unusable profile %r", experience.id, key
        )
        raise HTTPException(status_code=500, detail="This experience's difficulty profile is misconfigured.")

    row = db.execute(
        text(
            "SELECT assigned_perspective, assigned_level, assigned_by"
            "  FROM forgerange.experience_participants"
            " WHERE experience_id = :e AND participant_id = :p AND left_at IS NULL"
            " LIMIT 1"
        ),
        {"e": experience.id, "p": participant.id},
    ).one_or_none()
    assignment = (
        Assignment(row.assigned_perspective, row.assigned_level, row.assigned_by) if row else None
    )

    try:
        choice = choose_framing(
            profile, scales, assignment=assignment, perspective=body.perspective, level=body.level
        )
    except FramingConflict as e:
        raise HTTPException(status_code=409, detail=str(e))
    except DescriptorError as e:
        raise HTTPException(status_code=422, detail=str(e))

    snap = choice.snapshot

    # Refuse a level the infrastructure cannot build yet (needs a step the engine
    # does not implement, or a tool the template lacks) BEFORE anything is queued.
    problems = check_feasible(snap)
    if problems:
        raise HTTPException(
            status_code=422,
            detail="This level cannot be provisioned yet: " + "; ".join(problems),
        )

    return {
        "dreyfus_level": choice.level,
        "instruction_level": snap["instruction_level"],
        "environment_level": snap["environment_level"],
        "perspective": choice.perspective,
        "framing_source": choice.source,
        "framing_assigned_by": choice.assigned_by,
        "framing": snap,
        "framing_hash": snap["descriptor_hash"],
    }


@router.post("/", response_model=SessionStartOut, status_code=201)
def start_session_endpoint(
    body: SessionStartIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Ownership is born here: the created session is bound to the caller's own
    participant record. Every later action (status, console, complete) checks
    against that binding.
    """
    experience = db.get(Experience, body.experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")

    assert_can_play(user=current_user, experience=experience)

    participant = _resolve_participant(db, current_user)
    if participant is None:
        raise HTTPException(
            status_code=400,
            detail="No participant identity for this user",
        )

    # Decided before anything is queued: a bad choice or a conflict with the
    # instructor's assignment must not leave a session behind.
    framing = _framing_for_start(db, experience, participant, body)

    with RuntimeUnitOfWork() as uow:
        try:
            session = uow.sessions.create_queued_session(
                experience_id=body.experience_id,
                participant_id=participant.id,
                proxmox_node_id=DEFAULT_NODE_ID,
                framing=framing,
            )
            uow.commit()
        except AllocationConflictError:
            # The partial unique index doing the rejecting, not app logic —
            # experience_sessions_active_participant_uidx (migration 005).
            raise HTTPException(
                status_code=409,
                detail="You already have an active session",
            )

        queue_position = (
            uow.sessions.count_ahead_in_queue(DEFAULT_NODE_ID, session.created_at) + 1
        )

    # Flags for flag anchors are issued with the session. Best effort: they
    # are also issued on demand (ensure_session_flags is idempotent), so a
    # failure here must not fail a session that was already queued.
    try:
        ensure_session_flags(db, session.id)
        db.commit()
    except Exception:
        db.rollback()
        logging.getLogger(__name__).exception(
            "could not issue flags for session %s", session.id
        )

    return SessionStartOut(
        session_id=session.id,
        state=session.state,
        queue_position=queue_position,
    )


@router.get("/{session_id}/status", response_model=SessionStatusOut)
def get_session_status_endpoint(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    with RuntimeUnitOfWork() as uow:
        session = uow.sessions.get_session_by_id(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        experience = (
            db.query(Experience).filter(Experience.id == session.experience_id).first()
        )
        if experience is None:
            raise HTTPException(status_code=404, detail="Experience not found")

        if not _can_view_session(
            db,
            current_user,
            owning_participant_id=session.participant_id,
            experience=experience,
        ):
            raise HTTPException(status_code=403, detail="Insufficient privileges")

        queue_position = None
        vm_progress = None
        console = None

        if session.state == "queued":
            queue_position = (
                uow.sessions.count_ahead_in_queue(
                    session.proxmox_node_id, session.created_at
                )
                + 1
            )
        elif session.state == "starting":
            allocations = uow.session_vm_allocations.list_for_session(session_id)
            vm_progress = [
                VMProgressOut(role=a.role, provision_state=a.provision_state)
                for a in allocations
            ]
        elif session.state == "running":
            console = ConsoleInfoOut(
                ws_path=f"/api/sessions/{session_id}/console/socket",
                hint=(
                    "Open an RFB/noVNC client against this path (relative to "
                    "this app's own origin, not Proxmox) to view the "
                    "participant console."
                ),
            )

    return SessionStatusOut(
        session_id=session.id,
        state=session.state,
        queue_position=queue_position,
        vm_progress=vm_progress,
        console=console,
    )


class SessionCompleteIn(BaseModel):
    completed_by: Literal["participant", "instructor", "timeout"]
    response: Optional[str] = None
    anchor_id: Optional[UUID] = None


class SessionCompleteOut(BaseModel):
    session_id: UUID
    state: str


@router.post("/{session_id}/complete", response_model=SessionCompleteOut)
def complete_session_endpoint(
    session_id: UUID,
    body: SessionCompleteIn,
    current_user: User = Depends(get_current_user),
):
    with RuntimeUnitOfWork() as uow:
        session = uow.sessions.get_session_by_id(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="Session not found")

        # First real enforcement of play:submit (currently decorative per the
        # tenant-isolation audit). Coarse-grained on purpose: this checks the
        # capability, not "is this caller the session's own participant" —
        # that ownership check needs resolving Participant.user_id and is a
        # follow-up, not solved here.
        assert_has_capability(
            user=current_user,
            capability="play:submit",
            experience_id=session.experience_id,
        )

        if session.proxmox_node_id is None:
            raise HTTPException(
                status_code=409,
                detail="Session has no proxmox_node_id; cannot resolve its node",
            )

        proxmox = ProxmoxClient(str(session.proxmox_node_id))
        node_hostname = proxmox.discover_node_hostname()

        # Real service-to-service auth against POST /api/evidence/xapi (itself
        # admin-gated) is not solved here — see runtime/evidence/sink.py. This
        # will 401 until a real service credential is wired.
        sink = HttpEvidenceSink(
            api_base_url=os.getenv("FORGERANGE_API_BASE_URL", "http://127.0.0.1:8000"),
            auth_headers={},
        )

        try:
            complete_session(
                uow,
                proxmox,
                session_id=session_id,
                completed_by=body.completed_by,
                node_hostname=node_hostname,
                sink=sink,
                response=body.response,
                anchor_id=body.anchor_id,
            )
        except SessionNotFoundError:
            raise HTTPException(status_code=404, detail="Session not found")

        final = uow.sessions.get_session_by_id(session_id)

    return SessionCompleteOut(session_id=session_id, state=final.state)
