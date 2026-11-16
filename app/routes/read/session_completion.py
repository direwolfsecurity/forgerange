# app/routes/read/session_completion.py
"""
SESSION COMPLETION LENS — READ / RUNTIME VIEW

Assembles a completed session's intent (authored anchors), the player's
verbatim response, this session's scoped network evidence, and its timeline
— from data the play backend (runtime/session_completion.py,
runtime/evidence/engine.py) already produced. Read-only: no writes, no
capture/scoring logic here.

Session-scoping evidence: every xAPI statement the evidence engine emits
carries EXT_SESSION in its context extensions, and the full canonical record
in EXT_EVIDENCE_DATA (see runtime/evidence/engine.py) — this route filters
evidence_records.raw_statement (a JSONB blob already deserialized by the DB
driver) in Python rather than with JSONB path operators in SQL, since the
per-experience/participant row count is small and this stays a thin read,
not a query-planner exercise.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.policies import assert_has_capability
from app.core.security import get_current_user
from app.db import get_db
from app.models import User
from app.schemas.read.session_completion import (
    IntentAnchorOut,
    NetworkFlowOut,
    SessionCompletionOut,
    SessionEventOut,
    TimelineMarkerOut,
)

from runtime.evidence.engine import (
    EXT_EVIDENCE_DATA,
    EXT_SESSION,
    EXT_SOLVE_DESCRIPTOR,
    EXT_SOURCE,
)

router = APIRouter(prefix="/api/read/sessions", tags=["read"])


def _has_view_capability(user: User) -> bool:
    for capability in ("play:access", "content:read", "content:write"):
        try:
            assert_has_capability(user=user, capability=capability)
            return True
        except HTTPException:
            continue
    return False


@router.get(
    "/{session_id}/completion",
    response_model=SessionCompletionOut,
)
def get_session_completion(
    session_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_row = db.execute(
        text(
            """
            SELECT id, experience_id, participant_id, state, started_at, ended_at
            FROM experience_sessions
            WHERE id = :session_id
            """
        ),
        {"session_id": session_id},
    ).mappings().first()

    if session_row is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # Same-view-for-student-and-instructor: allow any capability that lets a
    # caller act in the play surface at all. Not participant-ownership
    # checked — see the module docstring / plan note, a follow-up.
    if not _has_view_capability(current_user):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    experience_id = session_row["experience_id"]
    participant_id = session_row["participant_id"]

    events_rows = db.execute(
        text(
            """
            SELECT event_type, actor_type, occurred_at, metadata_json
            FROM session_events
            WHERE session_id = :session_id
            ORDER BY occurred_at
            """
        ),
        {"session_id": session_id},
    ).mappings().all()
    events = [SessionEventOut.model_validate(dict(row)) for row in events_rows]

    # All versions of the experience's anchors; which ones are shown is
    # decided below, once this session's awards are known.
    anchor_rows = db.execute(
        text(
            """
            SELECT id AS anchor_id, key AS anchor_key, name AS anchor_name,
                   description AS anchor_description, enabled,
                   version AS anchor_version, source_anchor_id
            FROM anchors
            WHERE experience_id = :experience_id
            ORDER BY created_at
            """
        ),
        {"experience_id": experience_id},
    ).mappings().all()

    # Bounded by experience+participant (indexed columns); session-scoping
    # itself happens in Python against each row's raw_statement below.
    evidence_rows = db.execute(
        text(
            """
            SELECT id, verb_iri, raw_statement
            FROM evidence_records
            WHERE experience_id = :experience_id
              AND participant_id = :participant_id
            ORDER BY statement_timestamp
            """
        ),
        {"experience_id": experience_id, "participant_id": participant_id},
    ).mappings().all()

    session_id_str = str(session_id)
    response_text: str | None = None
    response_captured_at = None
    network_flows: list[dict] = []
    session_evidence_ids: set[UUID] = set()

    for row in evidence_rows:
        statement = row["raw_statement"] or {}
        extensions = (
            (statement.get("context") or {}).get("extensions") or {}
        )
        # Session-scoping: a participant may replay the same experience
        # across many sessions (repeat play, never deleted) — without this
        # check, evidence/awards from a completely different attempt would
        # leak into this session's view.
        if extensions.get(EXT_SESSION) != session_id_str:
            continue

        session_evidence_ids.add(row["id"])

        evidence_data = extensions.get(EXT_EVIDENCE_DATA) or {}
        source = extensions.get(EXT_SOURCE)

        if source == "player_response":
            response_text = evidence_data.get("response_text")
            response_captured_at = evidence_data.get("timestamp")
        elif source == "zeek_conn":
            descriptor = extensions.get(EXT_SOLVE_DESCRIPTOR) or {}
            network_flows.append(
                {
                    "evidence_record_id": row["id"],
                    "timestamp": evidence_data.get("timestamp"),
                    "source_ip": evidence_data.get("source_ip"),
                    "destination_ip": evidence_data.get("destination_ip"),
                    "destination_port": evidence_data.get("destination_port"),
                    "protocol": evidence_data.get("protocol"),
                    "duration_s": _to_float(descriptor.get("duration_s")),
                    "bytes_orig": _to_float(descriptor.get("bytes_orig")),
                    "bytes_resp": _to_float(descriptor.get("bytes_resp")),
                }
            )
    if session_evidence_ids:
        award_rows = db.execute(
            text(
                """
                SELECT anchor_id, evidence_record_id, awarded_at
                FROM anchor_awards
                WHERE evidence_record_id = ANY(CAST(:evidence_record_ids AS uuid[]))
                """
            ),
            {"evidence_record_ids": list(session_evidence_ids)},
        ).mappings().all()
    else:
        award_rows = []

    awards_by_anchor = {row["anchor_id"]: row for row in award_rows}
    awarded_evidence_ids = {row["evidence_record_id"] for row in award_rows}

    # One row per anchor key: the version this session was awarded against
    # if there is one (possibly since retired by a later copy), otherwise the
    # version that is live now. An award therefore always shows the exact
    # anchor version that produced it, never a successor's wording.
    awarded_keys = {
        row["anchor_key"]
        for row in anchor_rows
        if row["anchor_id"] in awards_by_anchor
    }
    intent_rows = [
        row
        for row in anchor_rows
        if row["anchor_id"] in awards_by_anchor
        or (row["enabled"] and row["anchor_key"] not in awarded_keys)
    ]

    intent = [
        IntentAnchorOut(
            anchor_id=row["anchor_id"],
            anchor_key=row["anchor_key"],
            anchor_name=row["anchor_name"],
            anchor_description=row["anchor_description"],
            anchor_version=row["anchor_version"],
            source_anchor_id=row["source_anchor_id"],
            retired=not row["enabled"],
            awarded=row["anchor_id"] in awards_by_anchor,
            awarded_at=(
                awards_by_anchor[row["anchor_id"]]["awarded_at"]
                if row["anchor_id"] in awards_by_anchor
                else None
            ),
        )
        for row in intent_rows
    ]

    network = [
        NetworkFlowOut(
            timestamp=_epoch_to_dt(flow["timestamp"]),
            source_ip=flow["source_ip"],
            destination_ip=flow["destination_ip"],
            destination_port=(
                int(flow["destination_port"])
                if flow["destination_port"] is not None
                else None
            ),
            protocol=flow["protocol"],
            duration_s=flow["duration_s"],
            bytes_orig=flow["bytes_orig"],
            bytes_resp=flow["bytes_resp"],
        )
        for flow in network_flows
        if flow["timestamp"] is not None
    ]

    relevant_ports = {
        flow["destination_port"]
        for flow in network_flows
        if flow["evidence_record_id"] in awarded_evidence_ids
        and flow["destination_port"] is not None
    }
    relevant_timestamps = [
        n.timestamp for n in network if n.destination_port in relevant_ports
    ]

    marked_done_events = [e for e in events if e.event_type == "marked_done"]
    marked_done = marked_done_events[-1] if marked_done_events else None

    timeline = [
        TimelineMarkerOut(marker="started", at=session_row["started_at"]),
        TimelineMarkerOut(
            marker="first_traffic",
            at=min((n.timestamp for n in network), default=None),
        ),
        TimelineMarkerOut(
            marker="first_relevant_traffic",
            at=min(relevant_timestamps, default=None),
        ),
        TimelineMarkerOut(
            marker="last_activity",
            at=max((n.timestamp for n in network), default=None),
        ),
        TimelineMarkerOut(
            marker="marked_done",
            at=marked_done.occurred_at if marked_done else None,
            actor_type=marked_done.actor_type if marked_done else None,
        ),
    ]

    return SessionCompletionOut(
        session_id=session_row["id"],
        experience_id=experience_id,
        participant_id=participant_id,
        state=session_row["state"],
        started_at=session_row["started_at"],
        ended_at=session_row["ended_at"],
        events=events,
        timeline=timeline,
        intent=intent,
        response_text=response_text,
        response_captured_at=_epoch_to_dt(response_captured_at),
        network=network,
    )


def _to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _epoch_to_dt(value):
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    except (TypeError, ValueError):
        return None
