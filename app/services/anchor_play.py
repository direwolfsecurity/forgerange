# app/services/anchor_play.py
#
# Player-facing anchors: Prompt / Claim / Proof. PROVISIONAL design — see
# docs/anchor_play_slice_plan.md.
#
# A claim becomes an xAPI statement and goes through the ordinary evidence
# ingest, so the anchor-rule matcher (anchor_awarder) stays the single path
# to an award. This module decides what a claim IS (accepted, rejected,
# contradiction, ...), records it, and builds the statement; it never awards.
#
# "Token" is reserved for the economy currency. The per-session secret is a
# FLAG.

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from uuid import UUID

import re2  # google-re2: linear time, so a student-supplied string cannot
            # trigger catastrophic backtracking in an instructor's pattern.
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.anchor import Anchor
from app.models.anchor_claim import AnchorClaim
from app.models.anchor_rule import AnchorRule
from app.models.session_anchor_flag import SessionAnchorFlag

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

VERB_CLAIMED = "https://forgerange.local/verbs/claimed"
VERB_ATTEMPTED = "https://forgerange.local/verbs/attempted"

EXT_BASE = "https://forgerange.local/extensions/"
EXT_EXPERIENCE = EXT_BASE + "experience_id"
EXT_SESSION = EXT_BASE + "session_id"
EXT_SOURCE = EXT_BASE + "source"
EXT_ANCHOR = EXT_BASE + "anchor_id"
EXT_CLAIM_TYPE = EXT_BASE + "claim_type"
EXT_CLAIM_OUTCOME = EXT_BASE + "claim_outcome"
EXT_CLAIM_ID = EXT_BASE + "claim_id"
EXT_PROOF = EXT_BASE + "proof"
EXT_VALUE_HASH = EXT_BASE + "value_hash"
EXT_CONTRADICTION_SESSION = EXT_BASE + "contradiction_session_id"

SOURCE_PLAYER_CLAIM = "player_claim"

CLAIM_TYPES = ("observed", "flag", "answer")
VISIBILITIES = ("listed", "hidden_until_earned", "hidden_until_debrief")

# Limits. One place so a later revision changes them in one edit.
MAX_VALUE_CHARS = 500
MAX_PROOF_CHARS = 2000
MAX_PATTERN_CHARS = 200
RATE_LIMIT_MAX_ATTEMPTS = 10
RATE_LIMIT_WINDOW = timedelta(minutes=10)

NORMALIZERS = ("trim", "casefold", "collapse_ws")
DEFAULT_NORMALIZE = ["trim", "casefold", "collapse_ws"]

DEBRIEF_STATES = ("stopping", "stopped")


def anchor_object_iri(experience_id: UUID, key: str) -> str:
    """
    The activity an anchor's claims are about. Keyed on the anchor KEY, not
    its id, so a rule copied to the next anchor version keeps matching.
    """
    # Trailing slash: rules match on an IRI PREFIX, and without it the anchor
    # "a" would also match the anchor "ab".
    return (
        f"https://forgerange.local/experiences/{experience_id}/anchors/"
        f"{quote(key, safe='')}/"
    )


# ---------------------------------------------------------------------------
# Authoring validation and answer matching
# ---------------------------------------------------------------------------

class ClaimSpecError(ValueError):
    """Raised at authoring time; the routes turn it into a 422."""


def normalize(value: str, steps: list[str]) -> str:
    out = value
    if "trim" in steps:
        out = out.strip()
    if "collapse_ws" in steps:
        out = re.sub(r"\s+", " ", out)
    if "casefold" in steps:
        out = out.casefold()
    return out


def validate_anchor_play_fields(
    *,
    claim_type: str,
    claim_spec: dict[str, Any] | None,
    visibility: str,
    reveal_reason: str | None,
) -> dict[str, Any]:
    """
    Check the player-facing fields of an anchor and return the claim_spec to
    store. Raises ClaimSpecError with a message fit to show an author.
    """
    if claim_type not in CLAIM_TYPES:
        raise ClaimSpecError(f"claim_type must be one of {', '.join(CLAIM_TYPES)}")
    if visibility not in VISIBILITIES:
        raise ClaimSpecError(f"visibility must be one of {', '.join(VISIBILITIES)}")

    if visibility != "listed":
        if claim_type == "answer":
            raise ClaimSpecError(
                "A hidden anchor cannot be an answer anchor: the player "
                "cannot answer what they cannot see. Use a flag or observed."
            )
        if not (reveal_reason and reveal_reason.strip()):
            raise ClaimSpecError(
                "A hidden anchor needs a reveal_reason: hidden anchors are "
                "always revealed eventually, with the reason."
            )

    spec = dict(claim_spec or {})

    if claim_type != "answer":
        if spec:
            raise ClaimSpecError(f"claim_spec is only used by answer anchors, not {claim_type}")
        return {}

    mode = spec.get("mode", "exact")
    if mode not in ("exact", "regex"):
        raise ClaimSpecError("claim_spec.mode must be 'exact' or 'regex'")

    accepted = spec.get("accepted")
    if (
        not isinstance(accepted, list)
        or not accepted
        or not all(isinstance(a, str) and a.strip() for a in accepted)
    ):
        raise ClaimSpecError("claim_spec.accepted must be a non-empty list of non-empty strings")

    steps = spec.get("normalize", DEFAULT_NORMALIZE)
    if not isinstance(steps, list) or any(s not in NORMALIZERS for s in steps):
        raise ClaimSpecError(f"claim_spec.normalize may only contain {', '.join(NORMALIZERS)}")

    if mode == "regex":
        for pattern in accepted:
            if len(pattern) > MAX_PATTERN_CHARS:
                raise ClaimSpecError(f"A pattern is longer than {MAX_PATTERN_CHARS} characters")
            try:
                _compile(pattern, steps)
            except re2.error as exc:
                # RE2 has no backreferences or lookaround; say so plainly.
                raise ClaimSpecError(
                    f"Pattern {pattern!r} is not valid RE2 syntax "
                    f"(no backreferences or lookaround): {exc}"
                )

    return {"mode": mode, "accepted": accepted, "normalize": steps}


def _compile(pattern: str, steps: list[str]):
    return re2.compile(("(?i)" if "casefold" in steps else "") + pattern)


def answer_matches(spec: dict[str, Any], value: str) -> bool:
    """True if value satisfies the stored (already validated) claim_spec."""
    if len(value) > MAX_VALUE_CHARS:
        return False
    steps = spec.get("normalize", DEFAULT_NORMALIZE)
    accepted = spec.get("accepted") or []
    candidate = normalize(value, steps)

    if spec.get("mode", "exact") == "regex":
        return any(
            _compile(pattern, steps).fullmatch(candidate) is not None
            for pattern in accepted
        )
    return any(candidate == normalize(a, steps) for a in accepted)


# ---------------------------------------------------------------------------
# Visibility
# ---------------------------------------------------------------------------

def anchor_visible(*, visibility: str, awarded: bool, session_state: str) -> bool:
    """
    Whether a PLAYER may see an anchor. Instructors see everything; callers
    skip this for them. Finding a hidden anchor (an award) reveals it.
    """
    if visibility == "listed" or awarded:
        return True
    if visibility == "hidden_until_debrief":
        return session_state in DEBRIEF_STATES
    return False


# ---------------------------------------------------------------------------
# Flags
# ---------------------------------------------------------------------------

def new_flag() -> str:
    return "FR{" + secrets.token_urlsafe(16) + "}"


def ensure_session_flags(db: Session, session_id: UUID) -> list[SessionAnchorFlag]:
    """
    Issue a flag for every enabled flag anchor of the session's experience
    that does not have one yet. Idempotent, so it can be called from session
    start, from the instructor endpoint and from claim handling alike.
    Flushes; the caller commits.
    """
    experience_id = db.execute(
        text("SELECT experience_id FROM experience_sessions WHERE id = :s"),
        {"s": session_id},
    ).scalar()
    if experience_id is None:
        return []

    anchor_ids = db.execute(
        select(Anchor.id)
        .where(Anchor.experience_id == experience_id)
        .where(Anchor.enabled.is_(True))
        .where(Anchor.claim_type == "flag")
    ).scalars().all()

    for anchor_id in anchor_ids:
        db.execute(
            pg_insert(SessionAnchorFlag)
            .values(session_id=session_id, anchor_id=anchor_id, flag=new_flag())
            .on_conflict_do_nothing(constraint="session_anchor_flags_session_anchor_key")
        )
    db.flush()

    return list(
        db.execute(
            select(SessionAnchorFlag).where(SessionAnchorFlag.session_id == session_id)
        ).scalars()
    )


# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------

def attempts_in_window(
    db: Session,
    *,
    participant_id: UUID,
    session_id: UUID,
    claim_type: str,
    anchor_id: UUID | None,
) -> int:
    """
    Recent attempts that count against the limit. Answers are limited per
    anchor. Flags are limited per session as a whole, because a flag
    submitted without naming an anchor cannot be attributed to one, and
    guessing is exactly what the limit exists for. Rate-limited attempts do
    not count, so the window recovers.
    """
    since = datetime.now(timezone.utc) - RATE_LIMIT_WINDOW
    q = (
        select(func.count())
        .select_from(AnchorClaim)
        .where(AnchorClaim.participant_id == participant_id)
        .where(AnchorClaim.claim_type == claim_type)
        .where(AnchorClaim.created_at >= since)
        .where(AnchorClaim.outcome != "rate_limited")
    )
    if claim_type == "answer":
        q = q.where(AnchorClaim.anchor_id == anchor_id)
    else:
        q = q.where(AnchorClaim.session_id == session_id)
    return db.execute(q).scalar_one()


def attempts_remaining(used: int) -> int:
    return max(0, RATE_LIMIT_MAX_ATTEMPTS - used)


# ---------------------------------------------------------------------------
# Deciding a claim
# ---------------------------------------------------------------------------

def value_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def holds_award(db: Session, anchor_id: UUID, participant_id: UUID) -> bool:
    """
    True if the participant already holds an award for this anchor's LINEAGE
    (any version, any session). An award is once per participant per lineage;
    skill credit is counted the same way (root_anchor_id).
    """
    return (
        db.execute(
            text(
                """
                SELECT 1
                FROM anchor_awards aw
                JOIN anchors held ON held.id = aw.anchor_id
                JOIN anchors this ON this.root_anchor_id = held.root_anchor_id
                WHERE this.id = :a AND aw.participant_id = :p
                LIMIT 1
                """
            ),
            {"a": anchor_id, "p": participant_id},
        ).first()
        is not None
    )


def held_lineages(db: Session, participant_id: UUID) -> dict[UUID, datetime]:
    """root_anchor_id -> when the participant first earned that lineage."""
    rows = db.execute(
        text(
            """
            SELECT k.root_anchor_id AS root, min(aw.awarded_at) AS at
            FROM anchor_awards aw
            JOIN anchors k ON k.id = aw.anchor_id
            WHERE aw.participant_id = :p
            GROUP BY k.root_anchor_id
            """
        ),
        {"p": participant_id},
    ).mappings().all()
    return {r["root"]: r["at"] for r in rows}


def decide_flag_claim(
    db: Session,
    *,
    session_id: UUID,
    participant_id: UUID,
    value: str,
    named_anchor_id: UUID | None,
) -> tuple[str, str, UUID | None, UUID | None]:
    """
    Returns (outcome, reason, resolved_anchor_id, contradiction_session_id).

    One general submit: the value is matched against every flag of the
    session. A flag issued to a different session never awards; it is a
    contradiction.
    """
    flag = db.execute(
        select(SessionAnchorFlag).where(SessionAnchorFlag.flag == value.strip())
    ).scalar_one_or_none()

    if flag is None:
        return "rejected", "That is not a flag for this session.", None, None

    if flag.session_id != session_id:
        return (
            "contradiction",
            "This flag belongs to another session.",
            flag.anchor_id,
            flag.session_id,
        )

    if named_anchor_id is not None and flag.anchor_id != named_anchor_id:
        return "rejected", "That flag is not for this anchor.", None, None

    # A correct flag for something already held (earlier in this session or
    # in a previous one) is still recorded as a correct claim; it just does
    # not award twice.
    if holds_award(db, flag.anchor_id, participant_id):
        return (
            "already_awarded",
            "Flag accepted. You already hold this one.",
            flag.anchor_id,
            None,
        )

    return "accepted", "Flag accepted.", flag.anchor_id, None


def decide_answer_claim(
    db: Session,
    *,
    participant_id: UUID,
    anchor: Anchor,
    value: str,
) -> tuple[str, str]:
    if not answer_matches(anchor.claim_spec or {}, value):
        return "rejected", "That is not the answer."
    if holds_award(db, anchor.id, participant_id):
        return "already_awarded", "Correct. You already hold this one."
    return "accepted", "Answer accepted."


# ---------------------------------------------------------------------------
# The statement
# ---------------------------------------------------------------------------

def build_claim_statement(
    *,
    claim: AnchorClaim,
    experience_id: UUID,
    anchor: Anchor | None,
    anchor_key: str | None,
) -> dict[str, Any]:
    """
    xAPI for one attempt. Correct claims (accepted, already_awarded) use the `claimed` verb, which is
    what an auto-created anchor rule matches; every other outcome is
    `attempted` with result.success false, which no rule matches.

    The accepted answer is never put in a statement. A flag value is not sent
    either (its hash is), so a statement cannot be replayed as a flag.
    """
    # A correct claim is a `claimed` statement even when the award already
    # exists: it is evidence of the claim, and the awarder will not award
    # twice for one lineage.
    accepted = claim.outcome in ("accepted", "already_awarded")
    extensions: dict[str, Any] = {
        EXT_EXPERIENCE: str(experience_id),
        EXT_SESSION: str(claim.session_id),
        EXT_SOURCE: SOURCE_PLAYER_CLAIM,
        EXT_CLAIM_ID: str(claim.id),
        EXT_CLAIM_TYPE: claim.claim_type,
        EXT_CLAIM_OUTCOME: claim.outcome,
        EXT_VALUE_HASH: claim.value_hash,
    }
    if claim.anchor_id is not None:
        extensions[EXT_ANCHOR] = str(claim.anchor_id)
    if claim.proof_text:
        extensions[EXT_PROOF] = claim.proof_text
    if claim.contradiction_session_id is not None:
        extensions[EXT_CONTRADICTION_SESSION] = str(claim.contradiction_session_id)

    verb_id = VERB_CLAIMED if accepted else VERB_ATTEMPTED
    object_key = anchor_key or "unresolved"

    statement: dict[str, Any] = {
        "actor": {
            "objectType": "Agent",
            "account": {
                "homePage": "https://forgerange.local",
                "name": str(claim.participant_id),
            },
        },
        "verb": {"id": verb_id, "display": {"en-US": "claimed" if accepted else "attempted"}},
        "object": {
            "id": anchor_object_iri(experience_id, object_key),
            "objectType": "Activity",
        },
        "context": {"extensions": extensions},
        "result": {"success": accepted},
        "timestamp": claim.created_at.astimezone(timezone.utc).isoformat(),
    }
    if claim.claim_type == "answer":
        statement["result"]["response"] = claim.value_text
    return statement


# ---------------------------------------------------------------------------
# The rule a claim anchor needs
# ---------------------------------------------------------------------------

def sync_claim_rule(db: Session, anchor: Anchor) -> None:
    """
    Flag and answer anchors are awarded by an ordinary anchor rule matching
    their `claimed` statement, so the rule matcher stays the single path to an
    award. Keep exactly that rule present for flag/answer anchors and absent
    for observed ones (whose rules the author writes against sensor evidence).
    Flushes; the caller commits. The caller has already ensured the anchor is
    not frozen by awards.
    """
    iri = anchor_object_iri(anchor.experience_id, anchor.key)
    existing = db.execute(
        select(AnchorRule)
        .where(AnchorRule.anchor_id == anchor.id)
        .where(AnchorRule.match_verb_iri == VERB_CLAIMED)
        .where(AnchorRule.match_object_iri_prefix == iri)
    ).scalars().all()

    if anchor.claim_type in ("flag", "answer"):
        if not existing:
            db.add(
                AnchorRule(
                    anchor_id=anchor.id,
                    match_verb_iri=VERB_CLAIMED,
                    match_object_iri_prefix=iri,
                    require_target_instance_id=False,
                )
            )
    else:
        for rule in existing:
            db.delete(rule)
    db.flush()


def anchors_without_rules(db: Session, experience_id: UUID) -> list[str]:
    """
    Keys of enabled anchors that have no rule. Such an anchor can never be
    awarded (zero rules match nothing), so an experience must not go
    operational with one. Retired versions are ignored.
    """
    return list(
        db.execute(
            select(Anchor.key)
            .where(Anchor.experience_id == experience_id)
            .where(Anchor.enabled.is_(True))
            .where(~select(AnchorRule.id).where(AnchorRule.anchor_id == Anchor.id).exists())
            .order_by(Anchor.created_at.asc())
        ).scalars()
    )
