# app/services/learn/pcap/exercise.py
#
# A PCAP exercise from the learn repo (packs/pcap/<id>/exercise.json): which
# scenario, its options, and questions written as templates. Pure functions:
# no database, no clock.
#
#   {
#     "scenario": "arp",
#     "options": {"noise_pairs": {"min": 2, "max": 5}, "unanswered": true},
#     "intro": "Open the capture in Wireshark ...",
#     "questions": [
#       {"id": "who-answered",
#        "ask": "Which MAC address answered the ARP request for {target_ip}?",
#        "answer": "target_mac",
#        "hint": "Replies have opcode 2. Try the filter arp.opcode == 2.",
#        "explain": "Frame {reply_frame} is the reply. Its sender MAC says {target_ip} is at {target_mac}.",
#        "points": 1}
#     ]
#   }
#
# Instead of "scenario" + "options", an exercise can bring its own traffic:
# "traffic": {hosts, values, steps, facts}, a recipe (see recipe.py).
#
# {name} in ask, hint and explain is a fact of the scenario, filled in from
# the student's own capture. "answer" names the fact that is the answer, so
# the right answer is always worked out from the capture, never typed in.
#
# Each question: 2 tries. Right on the first try with no hint = full
# points. Right after a hint or on the second try = half. Then it closes
# and shows the answer, the explanation and where it is in the capture.

from __future__ import annotations

import ipaddress
import random
import re

from .recipe import check_recipe, recipe_scenario
from .registry import SCENARIOS, generate_for
from .scenarios import Fact, FactSpec, Scenario, ScenarioError, check_options, fact_available

MAX_TRIES = 2
MAX_QUESTIONS = 30
EXERCISE_KEYS = {"scenario", "options", "traffic", "intro", "questions"}
QUESTION_KEYS = {"id", "ask", "answer", "hint", "explain", "points", "frameworks"}

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
HTML_TAG = re.compile(r"<\s*[A-Za-z!/]")
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
MAC_SEPARATORS = re.compile(r"[\s:.\-]")

# How many sample captures the checker makes to be sure a question's own
# wording never gives its answer away.
SAMPLE_SEEDS = (1, 2, 3, 4, 5, 6, 7, 8)


class AnswerFormatError(ValueError):
    """The answer is not even the right shape (not a MAC, not a number)."""


# ------------------------------------------------------------ checking a pack

def _text(value, name: str, low: int, high: int, errors: list[str], where: str, required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")
    elif HTML_TAG.search(value):
        errors.append(f"{where}: {name} has an HTML tag; use plain text")


def _whose(scenario: Scenario) -> str:
    return "traffic.facts" if scenario.key == "recipe" else f"the {scenario.key} scenario"


def _placeholders(text: str, scenario: Scenario, options: dict, errors: list[str], where: str) -> set[str]:
    names = set(PLACEHOLDER.findall(text))
    if PLACEHOLDER.sub("", text).count("{") or PLACEHOLDER.sub("", text).count("}"):
        errors.append(f"{where}: a {{ or }} that is not a {{fact_name}}")
    for name in sorted(names):
        spec = scenario.fact(name)
        if spec is None:
            errors.append(f"{where}: {{{name}}} is not a fact of {_whose(scenario)}")
        elif not fact_available(spec, options):
            errors.append(f"{where}: {{{name}}} needs the option {spec.needs}: true")
    return names


def check_exercise(doc, folder: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    """Check exercise.json. Returns (settings, questions, errors).

    refs_check(value, errors, where) checks a "frameworks" list (shared with
    flash cards, see packs.py).
    """
    where = f"{folder}/exercise.json"
    if not isinstance(doc, dict):
        return {}, [], [f"{where}: not a JSON object"]
    errors: list[str] = []
    extra = set(doc) - EXERCISE_KEYS
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")
    if "traffic" in doc:
        if "scenario" in doc or "options" in doc:
            errors.append(f"{where}: use either scenario (+ options) or traffic, not both")
            return {}, [], errors
        recipe_errors = check_recipe(doc["traffic"])
        if recipe_errors:
            return {}, [], errors + [f"{where}: {e}" for e in recipe_errors]
        scenario = recipe_scenario(doc["traffic"])
        run_error = sample_run_error(scenario)
        if run_error:
            return {}, [], errors + [f"{where}: {run_error}"]
    else:
        scenario = SCENARIOS.get(doc.get("scenario"))
        if scenario is None:
            errors.append(f"{where}: scenario must be one of {sorted(SCENARIOS)}, or give traffic (a recipe)")
            return {}, [], errors
    options = doc.get("options") or {}
    errors += [f"{where}: {e}" for e in check_options(scenario, doc.get("options"))]
    _text(doc.get("intro"), "intro", 1, 1000, errors, where, required=False)

    questions = doc.get("questions")
    if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS:
        errors.append(f"{where}: questions must be a list of 1 to {MAX_QUESTIONS}")
        return {}, [], errors

    seen: set[str] = set()
    clean: list[dict] = []
    for index, question in enumerate(questions):
        spot = f"{where} question {index + 1}"
        if not isinstance(question, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(question) - QUESTION_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        qid = question.get("id")
        if not isinstance(qid, str) or not SLUG.match(qid) or len(qid) > 64:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
        elif qid in seen:
            errors.append(f"{spot}: id {qid!r} is used twice")
        else:
            seen.add(qid)
            spot = f"{where} question {qid}"
        _text(question.get("ask"), "ask", 5, 400, errors, spot)
        _text(question.get("hint"), "hint", 1, 400, errors, spot, required=False)
        _text(question.get("explain"), "explain", 1, 800, errors, spot)
        points = question.get("points", 1)
        if not isinstance(points, int) or isinstance(points, bool) or not 1 <= points <= 5:
            errors.append(f"{spot}: points must be a whole number from 1 to 5")
        refs_check(question.get("frameworks"), errors, spot)

        answer = question.get("answer")
        spec = scenario.fact(answer) if isinstance(answer, str) else None
        if spec is None:
            errors.append(f"{spot}: answer must name a fact of {_whose(scenario)}")
        elif not fact_available(spec, options):
            errors.append(f"{spot}: the fact {answer} needs the option {spec.needs}: true")
        for part in ("ask", "hint", "explain"):
            text = question.get(part)
            if isinstance(text, str):
                names = _placeholders(text, scenario, options, errors, f"{spot} {part}")
                if part != "explain" and answer in names:
                    errors.append(f"{spot}: {part} shows {{{answer}}}, which is the answer")
        clean.append({k: question[k] for k in ("id", "ask", "answer", "hint", "explain", "points", "frameworks")
                      if k in question})

    if not errors:
        errors += _giveaway_errors(scenario, options, clean, where)
    if scenario.key == "recipe":
        settings = {"traffic": doc["traffic"]}
    else:
        settings = {"scenario": scenario.key, "options": options}
    if doc.get("intro"):
        settings["intro"] = doc["intro"]
    return settings, clean, errors


def sample_run_error(scenario: Scenario) -> str | None:
    """Run a recipe with the sample seeds. Every try must build: a fact that
    points at a frame or field that isn't there, a value of the wrong kind,
    too many frames ... is an error here, not in front of a student."""
    for seed in SAMPLE_SEEDS:
        try:
            generate_for(scenario, None, seed)
        except ScenarioError as error:
            return f"sample capture {seed}: {error}"
    return None


def _giveaway_errors(scenario: Scenario, options: dict, questions: list[dict], where: str) -> list[str]:
    """Make a few sample captures and refuse a question whose ask or hint
    already shows its answer (another fact with the same value, say)."""
    errors: list[str] = []
    for seed in SAMPLE_SEEDS:
        made = generate_for(scenario, options, seed)
        for question in questions:
            answer = made.facts.get(question["answer"])
            if answer is None or len(answer.value) < 7:  # numbers like "2" appear everywhere
                continue
            for part in ("ask", "hint"):
                text = question.get(part)
                if text and answer.value in render(text, made.facts):
                    errors.append(f"{where} question {question['id']}: its {part} can show the answer "
                                  f"({answer.value} in a sample capture). Ask about something else.")
                    return errors
    return errors


# ------------------------------------------------------------ playing

def render(text: str, facts: dict[str, Fact]) -> str:
    return PLACEHOLDER.sub(lambda m: facts[m.group(1)].value if m.group(1) in facts else m.group(0), text)


def normalize(spec: FactSpec, text: str) -> str:
    """The student's answer in a standard form, or AnswerFormatError."""
    raw = (text or "").strip()
    if not raw:
        raise AnswerFormatError("Type an answer first.")
    if len(raw) > 200:
        raise AnswerFormatError("That answer is too long.")
    if spec.kind == "mac":
        digits = MAC_SEPARATORS.sub("", raw).lower()
        if not re.fullmatch(r"[0-9a-f]{12}", digits):
            raise AnswerFormatError("That is not a MAC address. It looks like 00:50:56:ab:cd:ef.")
        return ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    if spec.kind == "ip":
        try:
            return str(ipaddress.IPv4Address(raw))
        except ValueError as error:
            raise AnswerFormatError("That is not an IPv4 address. It looks like 192.168.1.10.") from error
    if spec.kind == "number":
        digits = raw.replace(",", "")
        if not digits.isdigit():
            raise AnswerFormatError("Answer with a whole number, like 12.")
        return str(int(digits))
    if spec.choices:
        for choice in spec.choices:
            if choice.casefold() == raw.casefold():
                return choice
        raise AnswerFormatError("Pick one of the choices.")
    return " ".join(raw.casefold().split())


def expected(spec: FactSpec, fact: Fact) -> str:
    return normalize(spec, fact.value)


def new_state() -> dict:
    return {"state": "open", "tries": 0, "hint": False, "given": [], "points": 0}


def take_hint(state: dict) -> dict:
    if state["state"] == "open":
        state = {**state, "hint": True}
    return state


def submit(state: dict, spec: FactSpec, fact: Fact, points: int, text: str) -> tuple[dict, bool]:
    """Check one answer. Returns (new state, right?). Raises
    AnswerFormatError without using up a try."""
    if state["state"] != "open":
        raise ValueError("this question is closed")
    given = normalize(spec, text)
    right = given == expected(spec, fact)
    state = {**state, "tries": state["tries"] + 1, "given": [*state["given"], given]}
    if right:
        full = state["tries"] == 1 and not state["hint"]
        state["state"] = "right"
        state["points"] = points if full else points / 2
    elif state["tries"] >= MAX_TRIES:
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


def random_seed() -> int:
    """A new try's seed: fits a Postgres bigint, never shown to students."""
    return random.SystemRandom().randrange(1, 2**63 - 1)
