# app/routes/learn_pcap.py
#
# Learn: PCAP exercises (migration 021, pack type "pcap").
#
# A try starts like any Learn try (POST /api/learn/packs/{id}/attempts). For
# a pcap pack that try gets a secret random seed, and everything else is
# made again from it when needed:
#
#   GET  /api/learn/attempts/{id}/exercise     the questions, filled in from
#                                              this try's capture
#   GET  /api/learn/attempts/{id}/capture.pcap the capture to open in Wireshark
#   POST /api/learn/attempts/{id}/hint         show a question's hint
#   POST /api/learn/attempts/{id}/answer       check one answer
#
# Answers never leave the server while a question is open. When it closes
# (right, or out of tries) the student sees the answer, the explanation and
# where it is in the capture. "Try again" = a new try = a new capture.
#
# Only the student who owns a try can see or answer it.

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.learn import ContentPack, LearnAttempt
from app.schemas.learn import (
    AnswerIn,
    AnswerOut,
    AttemptOut,
    FrameOut,
    PcapAttemptOut,
    PcapQuestionOut,
    QuestionIn,
    RevealOut,
    WhereOut,
)
from app.services.learn.pcap import exercise as ex
from app.services.learn.pcap.registry import generate_for, scenario_for
from app.services.learn.pcap.scenarios import Generated, ScenarioError
from app.services.learn.pcap.trace import Frame, pcap_bytes

router = APIRouter(prefix="/api/learn", tags=["Learn"])


# ------------------------------------------------------------ helpers

def _attempt_out(a: LearnAttempt) -> AttemptOut:
    return AttemptOut(
        id=a.id, pack_id=a.content_pack_id, pack_version=a.pack_version, answers=a.answers or {},
        total=a.total, seen=a.seen, known=a.known, score=a.score, done=a.done,
        started_at=a.started_at, finished_at=a.finished_at,
    )


def _load(db: Session, attempt_id: UUID, user) -> tuple[LearnAttempt, ContentPack, Generated]:
    attempt = db.get(LearnAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such try")
    pack = db.get(ContentPack, attempt.content_pack_id)
    if pack is None or pack.type != "pcap" or attempt.seed is None:
        raise HTTPException(status_code=404, detail="That try is not a PCAP exercise")
    settings = pack.settings or {}
    try:
        scenario = scenario_for(settings)
    except ScenarioError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if attempt.generator != scenario.tag or attempt.pack_version != pack.version:
        raise HTTPException(status_code=409, detail="This activity was updated since you started. Start a new try.")
    try:
        made = generate_for(scenario, settings.get("options"), attempt.seed)
    except ScenarioError as error:
        # A recipe that works for the sample tries but not this one (rare). A new try gets a new seed.
        raise HTTPException(status_code=409, detail=f"This capture could not be made ({error}). "
                                                    "Start a new try.") from error
    return attempt, pack, made


def _row(frame: Frame, first_us: int) -> FrameOut:
    return FrameOut(number=frame.number, time=round((frame.time_us - first_us) / 1_000_000, 6),
                    source=frame.source, destination=frame.destination, protocol=frame.protocol,
                    length=len(frame.data), info=frame.info)


def _where(made: Generated, fact) -> WhereOut:
    out = WhereOut(filter=fact.filter or None)
    if fact.frame is None:
        return out
    frame = made.frames[fact.frame - 1]
    spot = frame.find(fact.field)
    out.frame = frame.number
    out.field = spot.name
    out.offset = spot.offset
    out.length = spot.length
    out.hex = frame.data.hex()
    out.row = _row(frame, made.frames[0].time_us)
    return out


def _exercise_out(attempt: LearnAttempt, pack: ContentPack, made: Generated) -> PcapAttemptOut:
    scenario = scenario_for(pack.settings)
    states = attempt.answers or {}
    questions = []
    for q in pack.items or []:
        spec = scenario.fact(q["answer"])
        fact = made.facts[q["answer"]]
        state = states.get(q["id"]) or ex.new_state()
        closed = state["state"] != "open"
        hint = q.get("hint")
        questions.append(PcapQuestionOut(
            id=q["id"],
            ask=ex.render(q["ask"], made.facts),
            kind=spec.kind,
            choices=list(spec.choices),
            points=q.get("points", 1),
            state=state["state"],
            tries_left=max(0, ex.MAX_TRIES - state["tries"]) if not closed else 0,
            has_hint=bool(hint),
            hint=ex.render(hint, made.facts) if hint and (state["hint"] or closed) else None,
            given=state["given"],
            earned=state["points"],
            reveal=RevealOut(
                answer=fact.value,
                explain=ex.render(q["explain"], made.facts),
                where=_where(made, fact),
            ) if closed else None,
        ))
    first = made.frames[0].time_us if made.frames else 0
    return PcapAttemptOut(
        attempt=_attempt_out(attempt),
        pack_title=pack.title,
        intro=(pack.settings or {}).get("intro"),
        file_name=f"{pack.pack_key}-{str(attempt.id)[:8]}.pcap",
        frame_count=len(made.frames),
        questions=questions,
        frames=[_row(f, first) for f in made.frames] if attempt.done else [],
    )


def _question(pack: ContentPack, question_id: str) -> dict:
    for q in pack.items or []:
        if q["id"] == question_id:
            return q
    raise HTTPException(status_code=404, detail="No such question")


def _save(db: Session, attempt: LearnAttempt, pack: ContentPack, states: dict) -> None:
    result = ex.summary(states, pack.items or [])
    attempt.answers = states
    attempt.total = result["total"]
    attempt.seen = result["seen"]
    attempt.known = result["known"]
    attempt.score = result["score"]
    now = datetime.now(timezone.utc)
    attempt.updated_at = now
    if result["done"] and not attempt.done:
        attempt.done = True
        attempt.finished_at = now
    db.commit()
    db.refresh(attempt)


# ------------------------------------------------------------ routes

@router.get("/attempts/{attempt_id}/exercise", response_model=PcapAttemptOut)
def get_exercise(attempt_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    return _exercise_out(attempt, pack, made)


@router.get("/attempts/{attempt_id}/capture.pcap")
def download_capture(attempt_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    name = f"{pack.pack_key}-{str(attempt.id)[:8]}.pcap"
    return Response(
        content=pcap_bytes(made.frames),
        media_type="application/vnd.tcpdump.pcap",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.post("/attempts/{attempt_id}/hint", response_model=PcapAttemptOut)
def show_hint(attempt_id: UUID, body: QuestionIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A hint halves the points the question can still earn."""
    attempt, pack, made = _load(db, attempt_id, user)
    question = _question(pack, body.question_id)
    if not question.get("hint"):
        raise HTTPException(status_code=404, detail="This question has no hint")
    states = dict(attempt.answers or {})
    states[question["id"]] = ex.take_hint(states.get(question["id"]) or ex.new_state())
    _save(db, attempt, pack, states)
    return _exercise_out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/answer", response_model=AnswerOut)
def answer(attempt_id: UUID, body: AnswerIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    question = _question(pack, body.question_id)
    states = dict(attempt.answers or {})
    state = states.get(question["id"]) or ex.new_state()
    if state["state"] != "open":
        raise HTTPException(status_code=409, detail="This question is closed. Start a new try to answer again.")
    spec = scenario_for(pack.settings).fact(question["answer"])
    try:
        state, right = ex.submit(state, spec, made.facts[question["answer"]], question.get("points", 1), body.answer)
    except ex.AnswerFormatError as error:
        # The wrong shape (not a MAC, not a number) does not use up a try.
        raise HTTPException(status_code=422, detail=str(error)) from error
    states[question["id"]] = state
    _save(db, attempt, pack, states)
    if right:
        message = "Right!" if state["points"] == question.get("points", 1) else "Right, for half points."
    elif state["state"] == "wrong":
        message = "Not quite. Here is the answer and where to find it."
    else:
        message = "Not quite. Try once more." + (" A hint can help." if question.get("hint") and not state["hint"]
                                                  else "")
    return AnswerOut(right=right, message=message, exercise=_exercise_out(attempt, pack, made))
