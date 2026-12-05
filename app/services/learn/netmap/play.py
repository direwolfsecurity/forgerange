# app/services/learn/netmap/play.py
#
# Scoring, the same way as PCAP exercises. Pure functions: no database, no clock.
#
# Read map, each question: 2 tries (1 if it has only two choices). Right on
# the first try with no hint = full points; after a hint or on the second
# try = half. Then it closes and shows the answer and why.
#
# Build map: a few checks (map.json "checks", default 3). Each check marks
# every goal met or not. A goal met on the first check with no hint = full
# points; met later, or after its hint = half; not met on the last check = 0.
# The try is done when every goal is met or the checks are used up; then the
# student sees a working answer.

from __future__ import annotations

import ipaddress
import random

from .build import board_problems, evaluate
from .model import MAX_TRIES, Fact


class AnswerFormatError(ValueError):
    """The answer is not even the right shape (not an address, not a number)."""


# ------------------------------------------------------------ read maps

def tries_for(fact: Fact) -> int:
    return 1 if len(fact.choices) == 2 else MAX_TRIES


def normalize(fact: Fact, text: str, devices: set[str] | None = None) -> str:
    """The student's answer in a standard form, or AnswerFormatError."""
    raw = (text or "").strip()
    if not raw:
        raise AnswerFormatError("Type an answer first.")
    if len(raw) > 100:
        raise AnswerFormatError("That answer is too long.")
    if fact.kind == "ip":
        try:
            return str(ipaddress.IPv4Address(raw))
        except ValueError as error:
            raise AnswerFormatError("That is not an IPv4 address. It looks like 192.168.1.10.") from error
    if fact.kind == "cidr":
        try:
            return str(ipaddress.IPv4Interface(raw.replace(" ", "")))
        except ValueError as error:
            raise AnswerFormatError("Write it with a slash, like 192.168.1.0/24.") from error
    if fact.kind == "number":
        digits = raw.replace(",", "")
        if not digits.isdigit():
            raise AnswerFormatError("Answer with a whole number, like 12.")
        return str(int(digits))
    if fact.kind == "device":
        if devices is not None and raw not in devices:
            raise AnswerFormatError("Click a device on the map.")
        return raw
    if fact.choices:
        for choice in fact.choices:
            if choice.casefold() == raw.casefold():
                return choice
        raise AnswerFormatError("Pick one of the choices.")
    return " ".join(raw.casefold().split())


def new_state() -> dict:
    return {"state": "open", "tries": 0, "hint": False, "given": [], "points": 0}


def take_hint(state: dict) -> dict:
    if state["state"] == "open":
        state = {**state, "hint": True}
    return state


def submit(state: dict, fact: Fact, points: int, text: str, devices: set[str]) -> tuple[dict, bool]:
    """Check one answer. Returns (new state, right?). Raises
    AnswerFormatError without using up a try."""
    if state["state"] != "open":
        raise ValueError("this question is closed")
    given = normalize(fact, text, devices)
    right = given == normalize(fact, fact.value)
    state = {**state, "tries": state["tries"] + 1, "given": [*state["given"], given]}
    if right:
        full = state["tries"] == 1 and not state["hint"]
        state["state"] = "right"
        state["points"] = points if full else points / 2
    elif state["tries"] >= tries_for(fact):
        state["state"] = "wrong"
        state["points"] = 0
    return state, right


def summary(states: dict[str, dict], questions: list[dict]) -> dict:
    """total = questions, seen = closed, known = right, score = % of points."""
    total_points = sum(q.get("points", 1) for q in questions)
    earned = sum(states.get(q["id"], {}).get("points", 0) for q in questions)
    closed = [q for q in questions if states.get(q["id"], {}).get("state", "open") != "open"]
    right = [q for q in questions if states.get(q["id"], {}).get("state") == "right"]
    return {
        "total": len(questions),
        "seen": len(closed),
        "known": len(right),
        "score": round(100 * earned / total_points) if total_points else 0,
        "done": bool(questions) and len(closed) == len(questions),
    }


# ------------------------------------------------------------ build maps

def new_build() -> dict:
    return {"board": {"at": {}, "links": []}, "checks": 0, "done": False, "goals": {}}


def build_hint(state: dict, goal_id: str) -> dict:
    """A goal's hint halves what it can still earn. Only for a goal not met yet."""
    goals = dict(state["goals"])
    mark = goals.get(goal_id) or {"met": False, "first": None, "hint": False, "points": 0}
    if not state["done"] and not mark["met"]:
        goals[goal_id] = {**mark, "hint": True}
    return {**state, "goals": goals}


def check_build(state: dict, settings: dict, goals: list[dict], board: dict) -> dict:
    """Use one check. Raises AnswerFormatError for a board that can't be read."""
    if state["done"]:
        raise ValueError("this try is done")
    problems = board_problems(settings, board)
    if problems:
        raise AnswerFormatError(problems[0])
    board = {"at": board["at"], "links": board["links"]}
    number = state["checks"] + 1
    results = evaluate(settings, goals, board)
    marks: dict[str, dict] = {}
    for goal in goals:
        old = state["goals"].get(goal["id"]) or {"met": False, "first": None, "hint": False, "points": 0}
        met = results[goal["id"]]
        first = (old["first"] or number) if met else None
        full = goal.get("points", 1)
        points = (full if first == 1 and not old["hint"] else full / 2) if met else 0
        marks[goal["id"]] = {"met": met, "first": first, "hint": old["hint"], "points": points}
    done = all(results.values()) or number >= settings.get("checks", 3)
    return {"board": board, "checks": number, "done": done, "goals": marks}


def save_board(state: dict, settings: dict, board: dict) -> dict:
    """Keep work in progress (no check used)."""
    if state["done"]:
        raise ValueError("this try is done")
    problems = board_problems(settings, board)
    if problems:
        raise AnswerFormatError(problems[0])
    return {**state, "board": {"at": board["at"], "links": board["links"]}}


def build_summary(state: dict, goals: list[dict]) -> dict:
    total_points = sum(g.get("points", 1) for g in goals)
    marks = state.get("goals", {})
    earned = sum(marks.get(g["id"], {}).get("points", 0) for g in goals)
    met = sum(1 for g in goals if marks.get(g["id"], {}).get("met"))
    done = bool(state.get("done"))
    return {
        "total": len(goals),
        "seen": len(goals) if done else met,
        "known": met,
        "score": round(100 * earned / total_points) if total_points else 0,
        "done": done,
    }


def random_seed() -> int:
    """A new try's seed: fits a Postgres bigint, never shown to students."""
    return random.SystemRandom().randrange(1, 2**63 - 1)
