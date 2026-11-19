# app/routes/play_anchors.py
#
# Player-facing anchors: list what the player may see, submit claims, read
# one's own attempt history. Plus two instructor-only reads: a session's
# flags (stand-in for finding the flag in the VM) and the contradictions
# list. PROVISIONAL design; see docs/anchor_play_slice_plan.md.
#
# A claim becomes an xAPI statement through the ordinary evidence ingest. This
# module never awards: the anchor-rule matcher does.

from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.capabilities import has_capability, resolve_nav_capabilities
from app.core.security import get_current_user
from app.db import get_db
from app.models import Experience, User
from app.models.anchor import Anchor
from app.models.anchor_claim import AnchorClaim
from app.models.session_anchor_flag import SessionAnchorFlag
from app.routes.sessions import (
    _instructor_can_view_session,
    _is_session_owner,
    _resolve_participant,
)
from app.schemas.play_anchors import (
    ClaimHistoryOut,
    ClaimIn,
    ClaimOut,
    ContradictionOut,
    PlayAnchorOut,
    SessionFlagOut,
)
from app.schemas.xapi import XAPIStatementIn
from app.services import anchor_play as play
from app.services import evidence_ingest

log = logging.getLogger(__name__)

router = APIRouter(tags=["Anchor play"])


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _load_session(db: Session, session_id: UUID):
    row = db.execute(
        text(
            "SELECT id, experience_id, participant_id, state "
            "FROM experience_sessions WHERE id = :s"
        ),
        {"s": session_id},
    ).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return row


def _own_session(
    db: Session, user: User, session_id: UUID, capability: str
):
    """The session, if the caller is the participant who owns it."""
    row = _load_session(db, session_id)
    # The session already exists and is bound to its participant, so the gate
    # here is ownership plus the role's coarse play capability. The scoped
    # assert_has_capability is not used: it prunes play:* whenever no event_id
    # is passed, which would refuse every non-admin player on an experience
    # that has no parent event (see the note in the slice plan).
    if not has_capability(
        resolve_nav_capabilities(user=user, org_id=user.org_id), capability
    ):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    participant = _resolve_participant(db, user)
    if participant is None or participant.id != row["participant_id"]:
        # Same answer as a missing session: do not confirm it exists.
        raise HTTPException(status_code=404, detail="Session not found")
    return row


def _awards_in_session(db: Session, session_id: UUID, participant_id: UUID) -> dict:
    """anchor_id -> awarded_at, for awards produced by evidence of this session."""
    rows = db.execute(
        text(
            """
            SELECT a.anchor_id, a.awarded_at
            FROM anchor_awards a
            JOIN evidence_records e ON e.id = a.evidence_record_id
            WHERE a.participant_id = :p
              AND e.raw_statement -> 'context' -> 'extensions' ->> CAST(:ext AS text) = :s
            """
        ),
        {"p": participant_id, "ext": play.EXT_SESSION, "s": str(session_id)},
    ).mappings().all()
    return {r["anchor_id"]: r["awarded_at"] for r in rows}


def _player_anchor_rows(
    db: Session, session_row, awards: dict, held: dict | None = None
) -> list[Anchor]:
    """
    One row per anchor key: the version this session was awarded against if
    there is one (possibly retired since), otherwise the live version. Then
    the visibility rules.
    """
    anchors = db.execute(
        select(Anchor)
        .where(Anchor.experience_id == session_row["experience_id"])
        .order_by(Anchor.created_at.asc())
    ).scalars().all()

    held = held or {}
    awarded_keys = {a.key for a in anchors if a.id in awards}
    chosen = [
        a for a in anchors
        if a.id in awards or (a.enabled and a.key not in awarded_keys)
    ]
    # Something earned in an earlier session counts as found: a hidden anchor
    # the participant already earned is not hidden from them.
    return [
        a for a in chosen
        if play.anchor_visible(
            visibility=a.visibility,
            awarded=a.id in awards or a.root_anchor_id in held,
            session_state=session_row["state"],
        )
    ]


# ---------------------------------------------------------------------------
# player: list
# ---------------------------------------------------------------------------

@router.get(
    "/api/play/sessions/{session_id}/anchors",
    response_model=list[PlayAnchorOut],
)
def list_play_anchors(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_row = _own_session(db, current_user, session_id, "play:access")
    participant_id = session_row["participant_id"]
    awards = _awards_in_session(db, session_id, participant_id)
    held = play.held_lineages(db, participant_id)

    flag_used = play.attempts_in_window(
        db,
        participant_id=participant_id,
        session_id=session_id,
        claim_type="flag",
        anchor_id=None,
    )

    out: list[PlayAnchorOut] = []
    for a in _player_anchor_rows(db, session_row, awards, held):
        if a.claim_type == "flag":
            used = flag_used
        elif a.claim_type == "answer":
            used = play.attempts_in_window(
                db,
                participant_id=participant_id,
                session_id=session_id,
                claim_type="answer",
                anchor_id=a.id,
            )
        else:
            used = 0

        awarded = a.id in awards
        earlier = not awarded and a.root_anchor_id in held
        hidden = a.visibility != "listed"
        out.append(
            PlayAnchorOut(
                anchor_id=a.id,
                name=a.name,
                prompt=a.prompt,
                claim_type=a.claim_type,
                status=(
                    "awarded" if awarded
                    else "previously_earned" if earlier
                    else "open"
                ),
                awarded_at=awards.get(a.id) or (held.get(a.root_anchor_id) if earlier else None),
                attempts_used=used,
                attempts_remaining=play.attempts_remaining(used),
                revealed=hidden,
                reveal_reason=a.reveal_reason if hidden else None,
            )
        )
    return out


# ---------------------------------------------------------------------------
# player: submit
# ---------------------------------------------------------------------------

@router.post(
    "/api/play/sessions/{session_id}/claims",
    response_model=ClaimOut,
)
async def submit_claim(
    session_id: UUID,
    body: ClaimIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_row = _own_session(db, current_user, session_id, "play:submit")
    participant_id = session_row["participant_id"]
    experience_id = session_row["experience_id"]

    if session_row["state"] != "running":
        raise HTTPException(status_code=409, detail="The session is not running.")

    # Resolve what is being claimed.
    named: Anchor | None = None
    if body.anchor_id is not None:
        named = db.get(Anchor, body.anchor_id)
        awards = _awards_in_session(db, session_id, participant_id)
        held = play.held_lineages(db, participant_id)
        visible_ids = {
            a.id for a in _player_anchor_rows(db, session_row, awards, held)
        }
        # Not listed for this player (wrong experience, hidden, retired and
        # unawarded) reads as missing, so a hidden anchor is not confirmed.
        if named is None or named.id not in visible_ids:
            raise HTTPException(status_code=404, detail="Anchor not found")
        if named.claim_type == "observed":
            raise HTTPException(
                status_code=422,
                detail="This anchor is observed; there is nothing to submit.",
            )
        claim_type = named.claim_type
    else:
        claim_type = "flag"

    value = body.value
    play.ensure_session_flags(db, session_id)

    # Every attempt is recorded, rate-limited ones included.
    used = play.attempts_in_window(
        db,
        participant_id=participant_id,
        session_id=session_id,
        claim_type=claim_type,
        anchor_id=named.id if named else None,
    )

    resolved_anchor_id: UUID | None = named.id if named else None
    contradiction_session_id: UUID | None = None

    if used >= play.RATE_LIMIT_MAX_ATTEMPTS:
        outcome, reason = "rate_limited", "Too many attempts. Try again shortly."
    elif claim_type == "flag":
        outcome, reason, resolved_anchor_id, contradiction_session_id = (
            play.decide_flag_claim(
                db,
                session_id=session_id,
                participant_id=participant_id,
                value=value,
                named_anchor_id=named.id if named else None,
            )
        )
    else:
        assert named is not None
        outcome, reason = play.decide_answer_claim(
            db, participant_id=participant_id, anchor=named, value=value
        )

    claim = AnchorClaim(
        session_id=session_id,
        participant_id=participant_id,
        anchor_id=resolved_anchor_id,
        claim_type=claim_type,
        value_text=value,
        value_hash=play.value_hash(value),
        proof_text=body.proof,
        outcome=outcome,
        reason=reason,
        contradiction_session_id=contradiction_session_id,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)

    if outcome == "rate_limited":
        # Recorded, not sent to the LRS (a flood must not become LRS traffic).
        raise HTTPException(status_code=429, detail=reason)

    # The anchor, for the statement's object and the response.
    anchor = db.get(Anchor, resolved_anchor_id) if resolved_anchor_id else None
    show_anchor = anchor is not None and outcome != "contradiction"
    anchor_key = anchor.key if show_anchor else None

    statement = play.build_claim_statement(
        claim=claim,
        experience_id=experience_id,
        anchor=anchor,
        anchor_key=anchor_key,
    )

    try:
        record = await evidence_ingest.ingest_statement(
            db, XAPIStatementIn(**statement)
        )
    except Exception as exc:  # noqa: BLE001 - the attempt must not be lost
        # An HTTPException comes from the ingest's own checks or the LRS call,
        # both of which happen before it writes anything; the session is
        # clean. Anything else may have left the transaction failed.
        if not isinstance(exc, HTTPException):
            db.rollback()
        detail = getattr(exc, "detail", None) or str(exc)
        claim = db.get(AnchorClaim, claim.id)
        claim.emit_error = str(detail)[:1000]
        db.commit()
        log.exception("claim %s recorded but not sent", claim.id)
        raise HTTPException(
            status_code=502,
            detail="Your attempt was recorded but could not be sent. Try again.",
        )

    claim = db.get(AnchorClaim, claim.id)
    claim.evidence_record_id = record.id
    db.commit()

    awarded = (
        db.execute(
            text("SELECT 1 FROM anchor_awards WHERE evidence_record_id = :r LIMIT 1"),
            {"r": record.id},
        ).first()
        is not None
    )

    return ClaimOut(
        claim_id=claim.id,
        outcome=outcome,
        reason=reason,
        anchor_id=anchor.id if show_anchor else None,
        anchor_name=anchor.name if show_anchor else None,
        awarded=awarded,
    )


# ---------------------------------------------------------------------------
# player: own history
# ---------------------------------------------------------------------------

@router.get(
    "/api/play/sessions/{session_id}/claims",
    response_model=list[ClaimHistoryOut],
)
def list_own_claims(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_row = _own_session(db, current_user, session_id, "play:access")

    rows = db.execute(
        select(AnchorClaim)
        .where(AnchorClaim.session_id == session_id)
        .where(AnchorClaim.participant_id == session_row["participant_id"])
        .order_by(AnchorClaim.created_at.asc())
    ).scalars().all()

    names = {
        a.id: a.name
        for a in db.execute(
            select(Anchor).where(
                Anchor.id.in_([r.anchor_id for r in rows if r.anchor_id])
            )
        ).scalars()
    }

    out = []
    for r in rows:
        # A named anchor is the player's own business; a flag's anchor is
        # shown only once it was accepted (a contradiction names nothing).
        show = r.anchor_id is not None and (
            r.claim_type == "answer" or r.outcome in ("accepted", "already_awarded")
        )
        out.append(
            ClaimHistoryOut(
                id=r.id,
                created_at=r.created_at,
                claim_type=r.claim_type,
                value_text=r.value_text,
                proof_text=r.proof_text,
                outcome=r.outcome,
                reason=r.reason,
                anchor_id=r.anchor_id if show else None,
                anchor_name=names.get(r.anchor_id) if show else None,
            )
        )
    return out


# ---------------------------------------------------------------------------
# instructor
# ---------------------------------------------------------------------------

def _require_instructor(db: Session, user: User, session_row) -> None:
    experience = db.get(Experience, session_row["experience_id"])
    if experience is None or not _instructor_can_view_session(
        db,
        user,
        owning_participant_id=session_row["participant_id"],
        experience=experience,
    ):
        raise HTTPException(status_code=404, detail="Session not found")


@router.get(
    "/api/sessions/{session_id}/flags",
    response_model=list[SessionFlagOut],
)
def list_session_flags(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Instructor only. The owning player is refused (they are meant to find the
    flag, not be handed it). Planting flags in the VM at clone time is the
    deferred piece that replaces this endpoint.
    """
    session_row = _load_session(db, session_id)
    _require_instructor(db, current_user, session_row)

    play.ensure_session_flags(db, session_id)
    db.commit()

    rows = db.execute(
        select(SessionAnchorFlag, Anchor)
        .join(Anchor, Anchor.id == SessionAnchorFlag.anchor_id)
        .where(SessionAnchorFlag.session_id == session_id)
        .order_by(Anchor.created_at.asc())
    ).all()
    return [
        SessionFlagOut(
            anchor_id=a.id, anchor_key=a.key, anchor_name=a.name, flag=f.flag
        )
        for f, a in rows
    ]


@router.get(
    "/api/anchors/experiences/{experience_id}/contradictions",
    response_model=list[ContradictionOut],
)
def list_contradictions(
    experience_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Instructor only: flags submitted into a session other than the one they
    were issued to. Shows both participants; the student never sees this.
    """
    experience = db.get(Experience, experience_id)
    if experience is None:
        raise HTTPException(status_code=404, detail="Experience not found")

    rows = db.execute(
        text(
            """
            SELECT c.id, c.created_at, c.anchor_id, c.participant_id,
                   c.session_id, c.contradiction_session_id, c.proof_text,
                   a.key AS anchor_key,
                   owner.participant_id AS owner_participant_id
            FROM anchor_claims c
            JOIN experience_sessions s ON s.id = c.session_id
            LEFT JOIN anchors a ON a.id = c.anchor_id
            LEFT JOIN experience_sessions owner
                   ON owner.id = c.contradiction_session_id
            WHERE c.outcome = 'contradiction'
              AND s.experience_id = :e
            ORDER BY c.created_at
            """
        ),
        {"e": experience_id},
    ).mappings().all()

    out = []
    for r in rows:
        if not _instructor_can_view_session(
            db,
            current_user,
            owning_participant_id=r["participant_id"],
            experience=experience,
        ):
            continue
        out.append(
            ContradictionOut(
                claim_id=r["id"],
                created_at=r["created_at"],
                experience_id=experience_id,
                anchor_id=r["anchor_id"],
                anchor_key=r["anchor_key"],
                claimant_participant_id=r["participant_id"],
                claimant_session_id=r["session_id"],
                flag_owner_session_id=r["contradiction_session_id"],
                flag_owner_participant_id=r["owner_participant_id"],
                proof_text=r["proof_text"],
            )
        )
    return out
