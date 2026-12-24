# app/services/practice/scoring.py
#
# Practice labs, step 5: answering questions, hints and the score.
#
# Rules (Tim, 2026-12-05):
# - Unlimited tries. A wrong try costs nothing; each try is counted.
# - A hint shows the task's hint text (at Competent, the tool line first) and halves the points of that task's
#   questions that are not answered yet (rounded up: 5 points -> 3).
# - Answers are checked only while the lab runs.
#
# What is kept on the run (practice_runs.answers, never sent as is):
#   {"questions": {qid: {"correct": bool, "tries": n, "points": p, "at": iso}},
#    "hints": {task_id: iso}}
# Wrong answers' text is not kept anywhere.
#
# The questions and their right answers are copied into the run's plan at
# Play (plan["tasks"]), so loading a new version of the lab mid-run changes
# nothing. Runs from before this step fall back to the pack.

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.learn import ContentPack
from app.models.practice import PracticeRun
from app.services.practice.lab import answer_hash, fill, hint_parts, lab_addresses, normalize_answer

VERB_ANSWERED = "http://adlnet.gov/expapi/verbs/answered"
VERB_COMPLETED = "http://adlnet.gov/expapi/verbs/completed"
VERB_INTERACTED = "http://adlnet.gov/expapi/verbs/interacted"

ANSWER_MAX = 200


class ScoreError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def run_tasks(db: Session, run: PracticeRun) -> list[dict]:
    tasks = (run.plan or {}).get("tasks")
    if tasks is not None:
        return tasks
    pack = db.get(ContentPack, run.content_pack_id) if run.content_pack_id else None
    return list(pack.items or []) if pack is not None else []


def run_hint_levels(db: Session, run: PracticeRun) -> list[int]:
    plan = run.plan or {}
    if "hint_levels" in plan:
        return list(plan["hint_levels"] or [])
    pack = db.get(ContentPack, run.content_pack_id) if run.content_pack_id else None
    return list(((pack.settings or {}) if pack else {}).get("hint_levels") or [])


def half(points: int) -> int:
    return (points + 1) // 2


def _state(run: PracticeRun) -> dict:
    answers = run.answers or {}
    return {"questions": dict(answers.get("questions") or {}), "hints": dict(answers.get("hints") or {})}


def total_points(tasks: list[dict]) -> int:
    return sum(q.get("points", 0) for task in tasks for q in task.get("questions") or [])


def score_of(run: PracticeRun) -> int:
    return sum(int(q.get("points") or 0) for q in _state(run)["questions"].values() if q.get("correct"))


def is_right(run: PracticeRun, question: dict, typed: str) -> bool:
    if "flag" in question:
        want = (run.flags or {}).get(question["flag"])
        return bool(want) and typed.strip() == want
    if "fact" in question:
        want = (run.facts or {}).get(question["fact"])
        if not want:
            return False
        # A port may be typed the way nmap prints it: 8022/tcp.
        right = {normalize_answer(want)} | ({f"{want}/tcp"} if want.isdigit() else set())
        return normalize_answer(typed) in right
    if "answer_sha256" in question:
        return answer_hash(typed) in {h.lower() for h in question["answer_sha256"]}
    return normalize_answer(typed) in {normalize_answer(a) for a in question.get("answers") or []}


def _find(tasks: list[dict], question_id: str) -> tuple[dict, dict]:
    for task in tasks:
        for question in task.get("questions") or []:
            if question.get("id") == question_id:
                return task, question
    raise ScoreError(404, "No such question in this lab.")


def _record(db: Session, run: PracticeRun, verb: str, result: dict | None, extra: dict) -> None:
    from app.services.practice.runs import record  # runs imports this module
    record(db, user_id=run.user_id, verb=verb, run=run, result=result, extra=extra)


def answer(db: Session, run: PracticeRun, question_id: str, typed: str, now: datetime) -> dict:
    """Check one answer. Returns what the student sees: right or not, the
    points it earned, the run's score. The run must be locked by the caller."""
    if run.state != "running":
        raise ScoreError(409, "Answers are checked while your lab is running.")
    typed = (typed or "").strip()
    if not typed:
        raise ScoreError(422, "Type an answer first.")
    if len(typed) > ANSWER_MAX:
        raise ScoreError(422, f"Answers are at most {ANSWER_MAX} characters.")
    tasks = run_tasks(db, run)
    task, question = _find(tasks, question_id)
    state = _state(run)
    seen = dict(state["questions"].get(question_id) or {"correct": False, "tries": 0, "points": 0})
    if seen.get("correct"):
        return _answer_out(run, tasks, question_id, seen, already=True)

    seen["tries"] = int(seen.get("tries") or 0) + 1
    right = is_right(run, question, typed)
    if right:
        points = int(question.get("points", 0))
        if task.get("id") in state["hints"]:
            points = half(points)
        seen.update(correct=True, points=points, at=now.isoformat())
    state["questions"][question_id] = seen
    run.answers = state  # a new dict, so the change is saved
    run.score = score_of(run)
    _record(db, run, VERB_ANSWERED,
            {"success": right, "score": {"raw": seen["points"] if right else 0,
                                         "max": int(question.get("points", 0))}},
            {"question": question_id, "task": task.get("id"), "try": seen["tries"]})
    if right and _all_right(tasks, state):
        total = total_points(tasks)
        _record(db, run, VERB_COMPLETED,
                {"success": True, "completion": True,
                 "score": {"raw": run.score, "max": total, "scaled": round(run.score / total, 4) if total else 0}},
                {})
    db.flush()
    return _answer_out(run, tasks, question_id, seen, already=False)


def _all_right(tasks: list[dict], state: dict) -> bool:
    ids = [q["id"] for task in tasks for q in task.get("questions") or []]
    return bool(ids) and all((state["questions"].get(i) or {}).get("correct") for i in ids)


def _answer_out(run: PracticeRun, tasks: list[dict], question_id: str, seen: dict, already: bool) -> dict:
    return {
        "question": question_id, "correct": bool(seen.get("correct")), "already": already,
        "tries": int(seen.get("tries") or 0), "points": int(seen.get("points") or 0),
        "score": run.score, "total_points": total_points(tasks),
        "done": _all_right(tasks, _state(run)),
    }


def take_hint(db: Session, run: PracticeRun, task_id: str, now: datetime) -> dict:
    """Show a task's hint. The first time, the task's unanswered questions
    drop to half points. Asking again shows the same hint for free."""
    if run.state != "running":
        raise ScoreError(409, "Hints open while your lab is running.")
    if run.level not in run_hint_levels(db, run):
        raise ScoreError(403, "There are no hints at this level.")
    tasks = run_tasks(db, run)
    task = next((t for t in tasks if t.get("id") == task_id), None)
    if task is None:
        raise ScoreError(404, "No such task in this lab.")
    if not hint_parts(task, run.level):
        raise ScoreError(404, "This task has no hint.")
    state = _state(run)
    first = task_id not in state["hints"]
    if first:
        state["hints"][task_id] = now.isoformat()
        run.answers = state
        _record(db, run, VERB_INTERACTED, None, {"hint": task_id})
        db.flush()
    return {"task": task_id, "hint": hint_text(run, task), "first": first}


def hint_text(run: PracticeRun, task: dict) -> str:
    values = lab_addresses((run.plan or {}).get("machines") or [])
    return "\n".join(fill(part, values) or "" for part in hint_parts(task, run.level))


def progress(db: Session, run: PracticeRun) -> dict[str, Any]:
    """For the student's run view: score, each question's state, hints taken (with their text)."""
    tasks = run_tasks(db, run)
    state = _state(run)
    by_task = {t.get("id"): t for t in tasks}
    return {
        "score": score_of(run),
        "total_points": total_points(tasks),
        "answers": {qid: {"correct": bool(q.get("correct")), "tries": int(q.get("tries") or 0),
                          "points": int(q.get("points") or 0)}
                    for qid, q in state["questions"].items()},
        "hints": {tid: hint_text(run, by_task[tid]) for tid in state["hints"] if tid in by_task},
        "done": _all_right(tasks, state),
    }


def teacher_summary(run: PracticeRun, tasks: list[dict]) -> dict:
    state = _state(run)
    ids = [q["id"] for task in tasks for q in task.get("questions") or []]
    return {
        "score": score_of(run), "total_points": total_points(tasks),
        "answered": sum(1 for i in ids if (state["questions"].get(i) or {}).get("correct")),
        "questions": len(ids), "hints": len(state["hints"]),
        "tries": sum(int(q.get("tries") or 0) for q in state["questions"].values()),
    }
