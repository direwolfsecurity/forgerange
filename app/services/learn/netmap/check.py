# app/services/learn/netmap/check.py
#
# Check a pack's map.json (packs/netmap/<id>/map.json) when it is loaded.
# Returns (settings, items, errors): settings is what ForgeRange keeps to
# make tries, items are the questions (read) or goals (build).
#
# A read map is checked by making 8 sample tries: every address must fit,
# every {fact} a question uses must be there in every try, and a question
# must never show its own answer.

from __future__ import annotations

import re

from .build import check_build_shape
from .model import FACT_KINDS, FACT_SLOT, MAX_QUESTIONS, MODES, SLUG, MapError, is_int, text_errors
from .readmap import check_read_shape, make

READ_KEYS = {"mode", "intro", "values", "zones", "networks", "devices", "links", "show_prefix", "questions"}
BUILD_KEYS = {"mode", "intro", "zones", "fixed", "parts", "goals", "checks", "solution", "explain"}
QUESTION_KEYS = {"id", "ask", "answer", "hint", "explain", "points", "frameworks"}
SAMPLE_SEEDS = (1, 2, 3, 4, 5, 6, 7, 8)


def check_map(doc, folder: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    """refs_check(value, errors, where) checks a "frameworks" list (shared
    with the other pack types, see packs.py)."""
    where = f"{folder}/map.json"
    if not isinstance(doc, dict):
        return {}, [], [f"{where}: not a JSON object"]
    mode = doc.get("mode")
    if mode not in MODES:
        return {}, [], [f"{where}: mode must be \"read\" (questions about a map) or \"build\" (drag and cable)"]
    errors: list[str] = []
    extra = set(doc) - (READ_KEYS if mode == "read" else BUILD_KEYS)
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)} for a {mode} map")
    text_errors(doc.get("intro"), "intro", 1, 1000, errors, where, required=False)
    if mode == "build":
        settings, goals, more = check_build_shape(doc, where, refs_check)
        errors += more
        if doc.get("intro"):
            settings["intro"] = doc["intro"]
        return (settings if not errors else {}), goals, errors
    settings, questions, more = _check_read(doc, where, refs_check)
    return (settings if not errors and not more else {}), questions, errors + more


def read_settings(doc: dict) -> dict:
    settings = {k: doc[k] for k in ("values", "zones", "networks", "devices", "links", "show_prefix", "intro")
                if k in doc}
    settings["mode"] = "read"
    settings.setdefault("links", [])
    return settings


def _check_read(doc: dict, where: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    errors = check_read_shape(doc, where)
    if errors:
        return {}, [], errors
    names = set((doc.get("values") or {}))
    nets = {n["id"] for n in doc["networks"]}
    devs = {d["id"] for d in doc["devices"]}
    clash = (names & nets) | (names & devs) | (nets & devs) | ({"you"} & (names | nets | devs))
    if clash:
        return {}, [], [f"{where}: {sorted(clash)} is used as more than one of a value, network and device id"]

    settings = read_settings(doc)
    tries = []
    for seed in SAMPLE_SEEDS:
        try:
            tries.append(make(settings, seed))
        except MapError as error:
            return {}, [], [f"{where}: sample try {seed}: {error}"]
    # A fact a question uses must be there in every try.
    facts = set(tries[0].facts)
    for made in tries[1:]:
        facts &= set(made.facts)

    questions = doc.get("questions")
    if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS:
        return {}, [], [f"{where}: questions must be a list of 1 to {MAX_QUESTIONS}"]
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
            continue
        if qid in seen:
            errors.append(f"{spot}: id {qid!r} is used twice")
        seen.add(qid)
        spot = f"{where} question {qid}"
        text_errors(question.get("ask"), "ask", 5, 400, errors, spot)
        text_errors(question.get("hint"), "hint", 1, 400, errors, spot, required=False)
        text_errors(question.get("explain"), "explain", 1, 800, errors, spot)
        points = question.get("points", 1)
        if not is_int(points) or not 1 <= points <= 5:
            errors.append(f"{spot}: points must be a whole number from 1 to 5")
        refs_check(question.get("frameworks"), errors, spot)
        answer = question.get("answer")
        if not isinstance(answer, str) or answer not in facts:
            errors.append(f"{spot}: answer must name a fact of this map, like you.gateway or inside.mask "
                          f"(got {answer!r})")
        for part in ("ask", "hint", "explain"):
            text = question.get(part)
            if not isinstance(text, str):
                continue
            rest = FACT_SLOT.sub("", text)
            if "{" in rest or "}" in rest:
                errors.append(f"{spot} {part}: a {{ or }} that is not a {{fact}}")
            used = set(FACT_SLOT.findall(text))
            for name in sorted(used - facts):
                errors.append(f"{spot} {part}: {{{name}}} is not a fact of this map")
            if part != "explain" and answer in used:
                errors.append(f"{spot}: {part} shows {{{answer}}}, which is the answer")
        clean.append({k: question[k] for k in ("id", "ask", "answer", "hint", "explain", "points", "frameworks")
                      if k in question})
    if not errors:
        errors += _giveaways(tries, clean, where)
    return settings, clean, errors


def render(text: str, facts: dict) -> str:
    return FACT_SLOT.sub(lambda m: facts[m.group(1)].shown if m.group(1) in facts else m.group(0), text)


def _contains(text: str, value: str) -> bool:
    """value appears in text as a whole (192.168.1.1 is not in 192.168.1.10)."""
    return re.search(r"(?<![0-9A-Za-z.])" + re.escape(value) + r"(?![0-9A-Za-z])", text) is not None


def _giveaways(tries: list, questions: list[dict], where: str) -> list[str]:
    for made in tries:
        for question in questions:
            fact = made.facts[question["answer"]]
            value = fact.shown
            if fact.kind not in ("ip", "cidr", "device") or len(value) < 4:
                continue  # numbers and words like "24" or "DMZ" turn up everywhere
            for part in ("ask", "hint"):
                text = question.get(part)
                if text and _contains(render(text, made.facts), value):
                    return [f"{where} question {question['id']}: its {part} can show the answer "
                            f"({value} in a sample try). Ask about something else."]
    return []


def fact_kinds() -> tuple[str, ...]:
    return FACT_KINDS
