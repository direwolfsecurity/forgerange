# app/routes/learn_netmap.py
#
# Learn: network map exercises (migration 023, pack type "netmap").
#
# A try starts like any Learn try (POST /api/learn/packs/{id}/attempts) and
# gets a secret random seed. A "read" map is made again from it when needed
# (new addresses every try); a "build" map is the same every try.
#
#   GET  /api/learn/attempts/{id}/map          the map, the questions or goals, my progress
#   POST /api/learn/attempts/{id}/map/hint     {question_id}: a question's or a goal's hint
#   POST /api/learn/attempts/{id}/map/answer   read: {question_id, answer}
#   PUT  /api/learn/attempts/{id}/map/board    build: keep my board (no check used)
#   POST /api/learn/attempts/{id}/map/check    build: check my board against the goals
#
# Answers never leave the server while a question is open, and a build's
# working answer only shows once the try is done. Only the student who owns
# a try can see or answer it.

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db import get_db
from app.models.learn import ContentPack, LearnAttempt
from app.schemas.learn import (
    AnswerIn,
    AttemptOut,
    BoardIn,
    MapAnswerOut,
    MapDeviceOut,
    MapGoalOut,
    MapQuestionOut,
    MapZoneOut,
    NetmapAttemptOut,
    QuestionIn,
)
from app.services.learn.netmap import play
from app.services.learn.netmap.check import render
from app.services.learn.netmap.model import COLS, ROWS, TAG, Made, MapError
from app.services.learn.netmap.readmap import labels, make

router = APIRouter(prefix="/api/learn", tags=["Learn"])


# ------------------------------------------------------------ helpers

def _attempt_out(a: LearnAttempt) -> AttemptOut:
    return AttemptOut(
        id=a.id, pack_id=a.content_pack_id, pack_version=a.pack_version, answers=a.answers or {},
        total=a.total, seen=a.seen, known=a.known, score=a.score, done=a.done,
        started_at=a.started_at, finished_at=a.finished_at,
    )


def _load(db: Session, attempt_id: UUID, user) -> tuple[LearnAttempt, ContentPack, Made | None]:
    attempt = db.get(LearnAttempt, attempt_id)
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="No such try")
    pack = db.get(ContentPack, attempt.content_pack_id)
    if pack is None or pack.type != "netmap" or attempt.seed is None:
        raise HTTPException(status_code=404, detail="That try is not a network map")
    if attempt.generator != TAG or attempt.pack_version != pack.version:
        raise HTTPException(status_code=409, detail="This activity was updated since you started. Start a new try.")
    settings = pack.settings or {}
    if settings.get("mode") != "read":
        return attempt, pack, None
    try:
        return attempt, pack, make(settings, attempt.seed)
    except MapError as error:  # every sample try worked when the pack loaded, so this is rare
        raise HTTPException(status_code=409, detail=f"This map could not be made ({error}). "
                                                    "Start a new try.") from error


def _zones(settings: dict) -> list[MapZoneOut]:
    return [MapZoneOut(id=z["id"], name=z["name"], area=z["area"]) for z in settings.get("zones", [])]


def _read_out(attempt: LearnAttempt, pack: ContentPack, made: Made) -> NetmapAttemptOut:
    settings = pack.settings or {}
    printed = labels(made, bool(settings.get("show_prefix")))
    states = attempt.answers or {}
    names = {d.id: d.name for d in made.devices}
    questions = []
    for q in pack.items or []:
        fact = made.facts[q["answer"]]
        state = states.get(q["id"]) or play.new_state()
        closed = state["state"] != "open"
        hint = q.get("hint")
        questions.append(MapQuestionOut(
            id=q["id"],
            ask=render(q["ask"], made.facts),
            kind=fact.kind,
            choices=list(fact.choices),
            points=q.get("points", 1),
            state=state["state"],
            tries_left=0 if closed else max(0, play.tries_for(fact) - state["tries"]),
            has_hint=bool(hint),
            hint=render(hint, made.facts) if hint and (state["hint"] or closed) else None,
            given=[names.get(g, g) if fact.kind == "device" else g for g in state["given"]],
            earned=state["points"],
            answer=fact.shown if closed else None,
            answer_device=fact.value if closed and fact.kind == "device" else None,
            explain=render(q["explain"], made.facts) if closed else None,
        ))
    return NetmapAttemptOut(
        attempt=_attempt_out(attempt), pack_title=pack.title, mode="read", intro=settings.get("intro"),
        cols=COLS, rows=ROWS, zones=_zones(settings),
        devices=[MapDeviceOut(id=d.id, kind=d.kind, name=d.name, at=list(d.at), labels=printed[d.id], you=d.you)
                 for d in made.devices],
        links=[list(link) for link in settings.get("links", [])],
        questions=questions,
    )


def _build_out(attempt: LearnAttempt, pack: ContentPack) -> NetmapAttemptOut:
    settings = pack.settings or {}
    state = attempt.answers or play.new_build()
    board = state.get("board") or {"at": {}, "links": []}
    marks = state.get("goals") or {}
    checked = state.get("checks", 0) > 0
    devices = [MapDeviceOut(id=d["id"], kind=d["kind"], name=d["name"], at=d["at"], fixed=True)
               for d in settings.get("fixed", [])]
    devices += [MapDeviceOut(id=p["id"], kind=p["kind"], name=p["name"], at=board["at"].get(p["id"]), fixed=False)
                for p in settings.get("parts", [])]
    goals = []
    for g in pack.items or []:
        mark = marks.get(g["id"]) or {}
        show_hint = mark.get("hint") or state.get("done")
        goals.append(MapGoalOut(
            id=g["id"], text=g["text"], points=g.get("points", 1),
            met=mark.get("met") if checked else None,
            has_hint=bool(g.get("hint")), hint=g.get("hint") if show_hint else None,
            earned=mark.get("points", 0),
        ))
    done = bool(state.get("done"))
    return NetmapAttemptOut(
        attempt=_attempt_out(attempt), pack_title=pack.title, mode="build", intro=settings.get("intro"),
        cols=COLS, rows=ROWS, zones=_zones(settings), devices=devices, links=board["links"],
        goals=goals, checks=state.get("checks", 0), checks_max=settings.get("checks", 3),
        explain=settings.get("explain") if done else None,
        solution=BoardIn(**settings["solution"]) if done and settings.get("solution") else None,
    )


def _out(attempt: LearnAttempt, pack: ContentPack, made: Made | None) -> NetmapAttemptOut:
    return _read_out(attempt, pack, made) if made is not None else _build_out(attempt, pack)


def _store(db: Session, attempt: LearnAttempt, answers: dict, result: dict) -> None:
    attempt.answers = answers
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


def _question(pack: ContentPack, question_id: str) -> dict:
    for q in pack.items or []:
        if q["id"] == question_id:
            return q
    raise HTTPException(status_code=404, detail="No such question")


def _build_only(pack: ContentPack) -> None:
    if (pack.settings or {}).get("mode") != "build":
        raise HTTPException(status_code=409, detail="This map has questions, not a build.")


def _board(body: BoardIn) -> dict:
    return {"at": body.at, "links": body.links}


# ------------------------------------------------------------ routes

@router.get("/attempts/{attempt_id}/map", response_model=NetmapAttemptOut)
def get_map(attempt_id: UUID, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    return _out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/map/hint", response_model=NetmapAttemptOut)
def show_hint(attempt_id: UUID, body: QuestionIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    """A hint halves the points a question or goal can still earn."""
    attempt, pack, made = _load(db, attempt_id, user)
    item = _question(pack, body.question_id)
    if not item.get("hint"):
        raise HTTPException(status_code=404, detail="This one has no hint")
    if made is not None:
        states = dict(attempt.answers or {})
        states[item["id"]] = play.take_hint(states.get(item["id"]) or play.new_state())
        _store(db, attempt, states, play.summary(states, pack.items or []))
    else:
        state = play.build_hint(attempt.answers or play.new_build(), item["id"])
        _store(db, attempt, state, play.build_summary(state, pack.items or []))
    return _out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/map/answer", response_model=MapAnswerOut)
def answer(attempt_id: UUID, body: AnswerIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    if made is None:
        raise HTTPException(status_code=409, detail="This map is a build: use Check.")
    question = _question(pack, body.question_id)
    states = dict(attempt.answers or {})
    state = states.get(question["id"]) or play.new_state()
    if state["state"] != "open":
        raise HTTPException(status_code=409, detail="This question is closed. Start a new try to answer again.")
    fact = made.facts[question["answer"]]
    try:
        state, right = play.submit(state, fact, question.get("points", 1), body.answer, {d.id for d in made.devices})
    except play.AnswerFormatError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    states[question["id"]] = state
    _store(db, attempt, states, play.summary(states, pack.items or []))
    if right:
        message = "Right." if state["points"] == question.get("points", 1) else "Right (half points)."
    elif state["state"] == "open":
        message = "Not it. One more try."
    else:
        message = "Not this time."
    return MapAnswerOut(right=right, message=message, exercise=_out(attempt, pack, made))


@router.put("/attempts/{attempt_id}/map/board", response_model=NetmapAttemptOut)
def save_board(attempt_id: UUID, body: BoardIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    _build_only(pack)
    state = attempt.answers or play.new_build()
    if state.get("done"):
        raise HTTPException(status_code=409, detail="This try is done. Start a new try to build again.")
    try:
        state = play.save_board(state, pack.settings, _board(body))
    except play.AnswerFormatError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    _store(db, attempt, state, play.build_summary(state, pack.items or []))
    return _out(attempt, pack, made)


@router.post("/attempts/{attempt_id}/map/check", response_model=NetmapAttemptOut)
def check(attempt_id: UUID, body: BoardIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    attempt, pack, made = _load(db, attempt_id, user)
    _build_only(pack)
    state = attempt.answers or play.new_build()
    if state.get("done"):
        raise HTTPException(status_code=409, detail="This try is done. Start a new try to build again.")
    try:
        state = play.check_build(state, pack.settings, pack.items or [], _board(body))
    except play.AnswerFormatError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    _store(db, attempt, state, play.build_summary(state, pack.items or []))
    return _out(attempt, pack, made)
