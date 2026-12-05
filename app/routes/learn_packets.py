# app/routes/learn_packets.py
#
# Learn: packet builder (pack type "packets"). The student is shown a
# packet and builds the reply.
#
# A try starts like any Learn try (POST /api/learn/packs/{id}/attempts) and
# gets a secret random seed. Hosts, addresses, ports and numbers are made
# again from it when needed, so every try is different:
#
#   GET  /api/learn/attempts/{id}/builder          the puzzles of this try
#   POST /api/learn/attempts/{id}/builder/hint     show a puzzle's hint
#   POST /api/learn/attempts/{id}/builder/answer   check one built packet
#
# Answers never leave the server while a puzzle is open. After a wrong
# first try the student sees WHICH boxes were wrong, not what goes in them.
# When the puzzle closes it shows the right packet and why.
#
# Only the student who owns a try can see or answer it.

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.learn import ContentPack, LearnAttempt
from app.schemas.learn import AttemptOut
from app.services.learn.packets import builder as pb

router = APIRouter(prefix="/api/learn", tags=["Learn"])


class PuzzleIn(BaseModel):
    puzzle_id: str = Field(max_length=64)


class BuildIn(BaseModel):
    puzzle_id: str = Field(max_length=64)
    layers: list[str] | None = Field(default=None, max_length=8)
    values: dict[str, str] = Field(default_factory=dict, max_length=40)


class BuilderOut(BaseModel):
    attempt: AttemptOut
    pack_title: str
    intro: str | None = None
    catalog: dict
    puzzles: list[dict]


class BuildResultOut(BaseModel):
    right: bool
    message: str
    builder: BuilderOut


# ------------------------------------------------------------ helpers

def _attempt_out(a: LearnAttempt) -> AttemptOut:
    return AttemptOut(
        id=a.id, pack_id=a.content_pack_id, pack_version=a.pack_version, answers=a.answers or {},
        total=a.total, seen=a.seen, known=a.known, score=a.score, done=a.done,
        started_at=a.started_at, finished_at=a.finished_at,
    )


def _load(db: Session, attempt_id: UUID, user) -> tuple[LearnAttempt, ContentPack, pb.TryMade]:
    attempt = db.get(LearnAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such try")
    pack = db.get(ContentPack, attempt.content_pack_id)
    if pack is None or pack.type != "packets" or attempt.seed is None:
        raise HTTPException(status_code=404, detail="That try is not a packet builder")
    if attempt.generator != pb.TAG or attempt.pack_version != pack.version:
        raise HTTPException(status_code=409, detail="This activity was updated since you started. Start a new try.")
    try:
        made = pb.make_try(pack.settings or {}, pack.items or [], attempt.seed)
    except pb.BuilderError as error:
        raise HTTPException(status_code=409, detail=f"This try could not be made ({error}). "
                                                    "Start a new try.") from error
    return attempt, pack, made


def _out(attempt: LearnAttempt, pack: ContentPack, made: pb.TryMade) -> BuilderOut:
    states = attempt.answers or {}
    return BuilderOut(
        attempt=_attempt_out(attempt),
        pack_title=pack.title,
        intro=(pack.settings or {}).get("intro"),
        catalog=pb.catalog(),
        puzzles=[pb.view(made.puzzles[p["id"]], states.get(p["id"])) for p in pack.items or []],
    )


def _puzzle(made: pb.TryMade, puzzle_id: str) -> pb.PuzzleTry:
    puzzle = made.puzzles.get(puzzle_id)
    if puzzle is None:
        raise HTTPException(status_code=404, detail="No such puzzle")
    return puzzle


def _save(db: Session, attempt: LearnAttempt, pack: ContentPack, states: dict) -> None:
    result = pb.summary(states, pack.items or [])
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

@router.get("/attempts/{attempt_id}/builder", response_model=BuilderOut)
def get_builder(attempt_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    return _out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/builder/hint", response_model=BuilderOut)
def show_hint(attempt_id: UUID, body: PuzzleIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A hint halves the points the puzzle can still earn."""
    attempt, pack, made = _load(db, attempt_id, user)
    puzzle = _puzzle(made, body.puzzle_id)
    if not puzzle.hint:
        raise HTTPException(status_code=404, detail="This puzzle has no hint")
    states = dict(attempt.answers or {})
    states[puzzle.id] = pb.take_hint(states.get(puzzle.id) or pb.new_state())
    _save(db, attempt, pack, states)
    return _out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/builder/answer", response_model=BuildResultOut)
def answer(attempt_id: UUID, body: BuildIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    puzzle = _puzzle(made, body.puzzle_id)
    states = dict(attempt.answers or {})
    state = states.get(puzzle.id) or pb.new_state()
    if state["state"] != "open":
        raise HTTPException(status_code=409, detail="This puzzle is closed. Start a new try to build it again.")
    try:
        state, result = pb.submit(state, puzzle, body.layers, body.values)
    except pb.AnswerFormatError as error:
        # An empty box or a value of the wrong shape does not use up a try.
        raise HTTPException(status_code=422, detail=str(error)) from error
    states[puzzle.id] = state
    _save(db, attempt, pack, states)
    if result["right"]:
        message = "Right!" if state["points"] == puzzle.points else "Right, for half points."
    elif state["state"] == "wrong":
        message = "Not quite. Here is the right packet, and why."
    else:
        wrong = sum(1 for ok in result["marks"].values() if not ok)
        parts = []
        if not result["stack_ok"]:
            parts.append("the layers are not right")
        if wrong:
            parts.append(f"{wrong} box{'es are' if wrong != 1 else ' is'} not right (marked)")
        message = "Not quite: " + " and ".join(parts) + ". One more try, for half points."
    return BuildResultOut(right=result["right"], message=message, builder=_out(attempt, pack, made))
