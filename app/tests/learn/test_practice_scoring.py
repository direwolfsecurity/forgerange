"""Practice labs, step 5: answers, flags, hints and the score.

The test lab (test_practice_labs.lab_doc) has two tasks:
  find-port: question "port" (answers 22 / 22/tcp, 10 points), with a hint
  log-in:    question "flag" (the run's own flag, 20 points), no hint
Hints are offered at Competent (level 3), where they start with the tool line."""

from app.models.learn import ContentPack
from app.models.practice import LearningStatement, PracticeRun
from app.services.practice.lab import answer_hash
from app.services.practice.scoring import VERB_ANSWERED, VERB_COMPLETED, half

from .test_practice_runs import Shared, db, make_lab, make_node, play, world  # noqa: F401  (fixtures)


def start(client, db, world, level=1):
    make_node(db)
    pack = make_lab(db)
    run = play(client, pack, level=level).json()
    world["worker"].run_once(wait=True)
    assert client.get(f"/api/practice/runs/{run['id']}").json()["state"] == "running"
    return run["id"], pack


def say(client, run_id, question, text):
    return client.post(f"/api/practice/runs/{run_id}/answers", json={"question": question, "answer": text})


def test_a_new_run_starts_at_zero(client, db, world):
    run_id, _ = start(client, db, world)
    run = client.get(f"/api/practice/runs/{run_id}").json()
    assert run["score"] == 0 and run["total_points"] == 30 and run["answers"] == {} and run["hints"] == {}
    assert run["done"] is False


def test_wrong_then_right_answers_and_tries(client, db, world):
    run_id, _ = start(client, db, world)
    r = say(client, run_id, "port", "telnet-port")
    assert r.status_code == 200, r.text
    assert r.json() == {"question": "port", "correct": False, "already": False, "tries": 1, "points": 0,
                        "score": 0, "total_points": 30, "done": False}
    # Spaces and case do not matter; any listed answer counts.
    r = say(client, run_id, "port", "  22/TCP ").json()
    assert r["correct"] and r["points"] == 10 and r["score"] == 10 and r["tries"] == 2
    # A right answer counts once.
    again = say(client, run_id, "port", "22").json()
    assert again["already"] and again["score"] == 10 and again["tries"] == 2

    view = client.get(f"/api/practice/runs/{run_id}").json()
    assert view["answers"]["port"] == {"correct": True, "tries": 2, "points": 10}
    # The text typed is not kept anywhere.
    assert "telnet" not in str(db.get(PracticeRun, run_id).answers)


def test_the_flag_is_this_runs_own(client, db, world):
    run_id, _ = start(client, db, world)
    flag = db.get(PracticeRun, run_id).flags["user-flag"]
    assert not say(client, run_id, "flag", "DW{not-it}").json()["correct"]
    # A flag is compared exactly (apart from outside spaces).
    assert not say(client, run_id, "flag", flag.lower() if flag != flag.lower() else flag.upper()).json()["correct"]
    r = say(client, run_id, "flag", f" {flag} ").json()
    assert r["correct"] and r["points"] == 20


def test_finishing_every_question_is_done_and_recorded(client, db, world):
    run_id, _ = start(client, db, world)
    say(client, run_id, "port", "22")
    r = say(client, run_id, "flag", db.get(PracticeRun, run_id).flags["user-flag"]).json()
    assert r["done"] and r["score"] == 30
    verbs = [s.verb for s in db.query(LearningStatement).filter(LearningStatement.practice_run_id == run_id)]
    assert verbs.count(VERB_ANSWERED) == 2 and verbs.count(VERB_COMPLETED) == 1
    done = db.query(LearningStatement).filter(LearningStatement.practice_run_id == run_id,
                                              LearningStatement.verb == VERB_COMPLETED).one()
    assert done.result["score"] == {"raw": 30, "max": 30, "scaled": 1.0}


def test_hashed_answers(client, db, world):
    run_id, pack = start(client, db, world)
    run = db.get(PracticeRun, run_id)
    plan = dict(run.plan)
    tasks = [dict(t) for t in plan["tasks"]]
    tasks[0] = dict(tasks[0], questions=[{"id": "port", "ask": "Which port?", "points": 10,
                                          "answer_sha256": [answer_hash("ssh")]}])
    plan["tasks"] = tasks
    run.plan = plan
    db.flush()
    assert not say(client, run_id, "port", "22").json()["correct"]
    assert say(client, run_id, "port", " SSH ").json()["correct"]


def test_a_hint_halves_the_tasks_points(client, db, world):
    run_id, _ = start(client, db, world, level=3)
    r = client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "find-port"})
    assert r.status_code == 200, r.text
    assert r.json() == {"task": "find-port", "hint": "Use nmap from your Kali box.\nOpen ports are in the PORT column.", "first": True}
    # Asking again shows the same hint, and costs nothing more.
    assert client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "find-port"}).json()["first"] is False
    assert say(client, run_id, "port", "22").json()["points"] == half(10) == 5
    view = client.get(f"/api/practice/runs/{run_id}").json()
    assert view["hints"] == {"find-port": "Use nmap from your Kali box.\nOpen ports are in the PORT column."} and view["score"] == 5
    # The other task is not touched.
    assert say(client, run_id, "flag", db.get(PracticeRun, run_id).flags["user-flag"]).json()["points"] == 20


def test_no_hints_where_the_level_has_none(client, db, world):
    run_id, _ = start(client, db, world, level=1)
    assert client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "find-port"}).status_code == 403


def test_a_task_without_a_hint(client, db, world):
    run_id, _ = start(client, db, world, level=3)
    assert client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "log-in"}).status_code == 404
    assert client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "nope"}).status_code == 404


def test_answers_only_while_running(client, db, world):
    run_id, _ = start(client, db, world)
    say(client, run_id, "port", "22")
    client.post(f"/api/practice/runs/{run_id}/stop")
    assert say(client, run_id, "port", "22").status_code == 409
    world["worker"].run_once(wait=True)
    # The score stays on the run after it ends.
    run = client.get(f"/api/practice/runs/{run_id}").json()
    assert run["state"] == "stopped" and run["score"] == 10
    terminated = db.query(LearningStatement).filter(LearningStatement.practice_run_id == run_id,
                                                    LearningStatement.verb.like("%terminated")).one()
    assert terminated.result["score"] == {"raw": 10, "max": 30}


def test_unknown_question_and_empty_answer(client, db, world):
    run_id, _ = start(client, db, world)
    assert say(client, run_id, "nope", "22").status_code == 404
    assert say(client, run_id, "port", "   ").status_code == 422


def test_another_students_run_is_not_found(client, db, world, auth_as):
    from .helpers import make_user
    from app.models.enums import RoleType
    run_id, _ = start(client, db, world)
    auth_as(make_user(db, RoleType.player, world["org"]))
    assert say(client, run_id, "port", "22").status_code == 404


def test_a_new_lab_version_mid_run_changes_nothing(client, db, world):
    run_id, pack = start(client, db, world)
    stored = db.get(ContentPack, pack.id)
    items = [dict(t) for t in stored.items]
    items[0] = dict(items[0], questions=[{"id": "port", "ask": "Which port?", "answers": ["2222"], "points": 50}])
    stored.items = items
    db.flush()
    r = say(client, run_id, "port", "22").json()
    assert r["correct"] and r["points"] == 10


def test_teacher_sees_the_score(client, db, world, auth_as):
    from .helpers import make_user
    from app.models.enums import RoleType
    run_id, _ = start(client, db, world, level=3)
    client.post(f"/api/practice/runs/{run_id}/hints", json={"task": "find-port"})
    say(client, run_id, "port", "21")
    say(client, run_id, "port", "22")
    auth_as(make_user(db, RoleType.super_admin))
    row = next(r for r in client.get("/api/operations/running").json()["labs"] if r["id"] == run_id)
    assert (row["score"], row["total_points"], row["answered"], row["questions"], row["hints"], row["tries"]) == (
        5, 30, 1, 2, 1, 2)
    line = next(l for l in client.get("/api/operations/log").json()["lines"] if l["id"] == f"lab:{run_id}")
    assert line["score"] == 5 and "score 5 of 30, 1 of 2 right, 1 hint" in line["detail"]


def test_my_runs_shows_finished_runs_with_their_answers(client, db, world, auth_as):
    from .helpers import make_user
    from app.models.enums import RoleType
    run_id, pack = start(client, db, world)
    say(client, run_id, "port", "22")
    assert client.get(f"/api/practice/labs/{pack.id}/my-runs").json() == []  # still running
    client.post(f"/api/practice/runs/{run_id}/stop")
    world["worker"].run_once(wait=True)
    [mine] = client.get(f"/api/practice/labs/{pack.id}/my-runs").json()
    assert mine["id"] == run_id and mine["score"] == 10 and mine["answers"]["port"]["correct"]
    auth_as(make_user(db, RoleType.player, world["org"]))
    assert client.get(f"/api/practice/labs/{pack.id}/my-runs").json() == []


# ------------------------------------------------------------ fact questions (randomized labs)

def test_is_right_grades_a_fact_against_this_runs_captured_value():
    from types import SimpleNamespace
    from app.services.practice.scoring import is_right
    run = SimpleNamespace(flags={}, facts={"port": "23", "service": "telnet"})
    # Right when it matches the captured fact, normalized (case/space-insensitive).
    assert is_right(run, {"fact": "port"}, "23")
    assert is_right(run, {"fact": "service"}, "  TELNET ")
    # Wrong value, and an unknown fact, both fail (never silently pass).
    assert not is_right(run, {"fact": "port"}, "22")
    assert not is_right(run, {"fact": "service"}, "ssh")
    assert not is_right(SimpleNamespace(flags={}, facts={}), {"fact": "port"}, "23")
    # An empty captured value never grades correct (mirror of the flag guard).
    assert not is_right(SimpleNamespace(flags={}, facts={"port": ""}), {"fact": "port"}, "")
