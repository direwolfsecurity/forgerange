"""Practice labs (pack type "lab"): checking lab.json, the Dreyfus
instruction markup, and the student routes. Golden cases for every level."""

import copy
import io
import json
import zipfile

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack
from app.services.learn.packs import _refs, read_archive
from app.services.practice.lab import answer_hash, check_lab, lab_addresses, normalize_answer, render_for_player

from .helpers import cards, make_org, make_user, pack_meta


def lab_meta(key="find-the-service", version="1.0.0"):
    meta = pack_meta(key, version)
    meta.update(type="lab", title="Find the service", minutes=30)
    return meta


def lab_doc():
    return {
        "objective": "Something on {network} offers remote access. Find it and report what it is.",
        "intro": "Your Kali box is {kali_ip}.",
        "machines": [
            {"id": "kali", "role": "attacker", "template": "practice-kali"},
            {"id": "target", "role": "target", "template": "practice-target"},
        ],
        "setup": [
            {"machine": "target", "do": "user", "name": "bob", "password": "sunshine"},
            {"machine": "target", "do": "flag", "id": "user-flag", "path": "/home/bob/flag.txt", "owner": "bob"},
        ],
        "hint_levels": [2, 3],
        "tasks": [
            {"id": "find-port", "title": "Find the open port",
             "goal": "Find the port the service on {target_ip} listens on.",
             "tool": "Use nmap from your Kali box.",
             "do": "nmap -sT {target_ip}",
             "expect": "A line under PORT that says open.",
             "hint": "Open ports are in the PORT column.",
             "frameworks": ["attack:T1046"],
             "questions": [{"id": "port", "ask": "Which port is open?", "answers": ["22", "22/tcp"], "points": 10}]},
            {"id": "log-in", "title": "Log in and read the flag",
             "goal": "Log in to the target as bob and read the flag in his home folder.",
             "questions": [{"id": "flag", "ask": "What is in flag.txt?", "flag": "user-flag", "points": 20}]},
        ],
    }


def lab_zip(packs: dict[str, tuple[dict, dict]], extra_cards: dict | None = None) -> bytes:
    """A labs repo zip: packs/lab/<id>/{pack.json, lab.json}, plus flash card packs if given."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("labs-v0.1.0/README.md", "readme")
        for key, (meta, doc) in packs.items():
            archive.writestr(f"labs-v0.1.0/packs/lab/{key}/pack.json", json.dumps(meta))
            archive.writestr(f"labs-v0.1.0/packs/lab/{key}/lab.json", json.dumps(doc))
        for key, (meta, doc) in (extra_cards or {}).items():
            archive.writestr(f"labs-v0.1.0/packs/flashcards/{key}/pack.json", json.dumps(meta))
            archive.writestr(f"labs-v0.1.0/packs/flashcards/{key}/cards.json", json.dumps(doc))
    return buffer.getvalue()


def check(doc):
    return check_lab(doc, "find-the-service", _refs)


# ------------------------------------------------------------ checking

def test_good_lab_reads_from_a_zip():
    [pack] = read_archive(lab_zip({"find-the-service": (lab_meta(), lab_doc())}))
    assert pack.errors == []
    assert [t["id"] for t in pack.items] == ["find-port", "log-in"]
    assert pack.settings["machines"][1] == {"id": "target", "role": "target", "template": "practice-target"}
    assert pack.settings["setup"][1]["path"] == "/home/bob/flag.txt"


def test_double_braces_are_plain_braces():
    doc = lab_doc()
    doc["tasks"][1]["goal"] = "Read the flag on {target_ip}. It looks like DW{{...}}."
    settings_, tasks, errors = check(doc)
    assert errors == []
    assert render_for_player(settings_, tasks, 1)["tasks"][1]["text"]["goal"] == \
        "Read the flag on 10.13.13.50. It looks like DW{...}."


def test_addresses_are_fixed_per_lab():
    machines = [{"id": "kali", "role": "attacker", "template": "k"}, {"id": "web", "role": "target", "template": "t"},
                {"id": "db", "role": "target", "template": "t"}]
    assert lab_addresses(machines) == {"network": "10.13.13.0/24", "kali_ip": "10.13.13.10",
                                       "web_ip": "10.13.13.50", "db_ip": "10.13.13.51"}


@pytest.mark.parametrize("change, message", [
    (lambda d: d["machines"][0].update(role="target"), "exactly one attacker"),
    (lambda d: d["machines"].pop(0), "one attacker and 1 to 5 targets"),
    (lambda d: d["tasks"][0].update(goal="Scan {web_ip} now."), "{web_ip} is not known"),
    (lambda d: d["tasks"][1]["questions"][0].update(flag="nope"), "is not a flag made in setup"),
    (lambda d: d["tasks"][1]["questions"][0].update(answers=["x"]), "give one of answers"),
    (lambda d: d["tasks"][0]["questions"][0].update(answer_sha256=["abc"]), "give one of answers"),
    (lambda d: d["tasks"][0]["questions"][0].pop("answers") and d["tasks"][0]["questions"][0].update(
        answer_sha256=["ABC"]), "SHA-256 hashes"),
    (lambda d: d["setup"][0].update(password_hash="$6$salt$hash"), "either password or password_hash"),
    (lambda d: d["setup"][0].pop("password") and d["setup"][0].update(password_hash="md5"), "crypt hash"),
    (lambda d: d["setup"][0].update(machine="kali"), "nothing is set up on the attacker"),
    (lambda d: d["setup"][1].update(owner="alice"), "must be root or a user made earlier"),
    (lambda d: d["setup"][0].update(name="root"), "not root"),
    (lambda d: d["setup"][1].update(path="/home/../etc/shadow"), "full file path"),
    (lambda d: d.update(hint_levels=[5]), "expert gets no hints"),
    (lambda d: d["tasks"][1].update(id="find-port"), "used twice"),
    (lambda d: d["tasks"][0].update(goal="<b>Scan</b> it"), "HTML tag"),
    (lambda d: d["machines"][1].update(id="my-target"), "no dashes"),
])
def test_bad_labs_are_refused(change, message):
    doc = copy.deepcopy(lab_doc())
    change(doc)
    _, _, errors = check(doc)
    assert any(message in e for e in errors), errors


def test_answers_can_be_hashed_for_a_public_repo():
    doc = lab_doc()
    question = doc["tasks"][0]["questions"][0]
    question.pop("answers")
    question["answer_sha256"] = [answer_hash("22"), answer_hash("22/TCP ")]
    doc["setup"][0].pop("password")
    doc["setup"][0]["password_hash"] = "$6$dwlab$" + "a" * 86
    _, tasks, errors = check(doc)
    assert errors == []
    assert tasks[0]["questions"][0]["answer_sha256"][1] == answer_hash("22/tcp")
    assert normalize_answer("  Open   SSH ") == "open ssh"


# ------------------------------------------------------------ the markup, level by level (golden)

def shown(level):
    settings_, tasks, errors = check(lab_doc())
    assert errors == []
    return render_for_player(settings_, tasks, level)


def test_level_1_novice_gets_the_exact_command():
    task = shown(1)["tasks"][0]
    assert task["title"] == "Find the open port"
    assert task["text"] == {"goal": "Find the port the service on 10.13.13.50 listens on.",
                            "tool": "Use nmap from your Kali box.", "do": "nmap -sT 10.13.13.50",
                            "expect": "A line under PORT that says open."}
    assert task["hint_available"] is False


def test_level_2_names_the_tool_and_offers_a_hint():
    task = shown(2)["tasks"][0]
    assert set(task["text"]) == {"goal", "tool"} and task["hint_available"] is True


def test_level_3_goal_and_hint():
    task = shown(3)["tasks"][0]
    assert set(task["text"]) == {"goal"} and task["hint_available"] is True


def test_level_4_goal_only():
    task = shown(4)["tasks"][0]
    assert set(task["text"]) == {"goal"} and task["hint_available"] is False


def test_level_5_expert_gets_the_objective_and_questions_only():
    lab = shown(5)
    assert lab["objective"] == "Something on 10.13.13.0/24 offers remote access. Find it and report what it is."
    for task in lab["tasks"]:
        assert task["title"] is None and task["text"] == {} and task["hint_available"] is False
    assert [q["id"] for t in lab["tasks"] for q in t["questions"]] == ["port", "flag"]


def test_same_questions_and_points_at_every_level():
    first = [(q["id"], q["points"], q["kind"]) for t in shown(1)["tasks"] for q in t["questions"]]
    for level in (2, 3, 4, 5):
        assert [(q["id"], q["points"], q["kind"]) for t in shown(level)["tasks"] for q in t["questions"]] == first
    assert shown(1)["total_points"] == 30


def test_players_never_see_answers_passwords_flags_or_hint_text():
    for level in (1, 2, 3, 4, 5):
        text = json.dumps(shown(level))
        for secret in ("22/tcp", "sunshine", "user-flag", "/home/bob/flag.txt", "Open ports are in the PORT column"):
            assert secret not in text, (level, secret)


# ------------------------------------------------------------ routes

@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture(autouse=True)
def empty_library(db):
    db.query(ContentPack).delete()
    db.flush()


def load_zip(client, data, keys):
    preview = client.post("/api/learn/library/upload",
                          files={"file": ("labs-v0.1.0.zip", data, "application/zip")}).json()
    rows = {p["key"]: p for p in preview["packs"]}
    assert all(rows[k]["status"] == "new" for k in keys), rows
    r = client.post("/api/learn/library/load", json={
        "token": preview["token"], "source": "upload", "source_ref": preview["source_ref"], "keys": keys})
    assert r.status_code == 200, r.text
    return {p["key"]: p["id"] for p in r.json()}


def test_labs_show_under_practice_and_not_under_learn(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    student = make_user(db, RoleType.player, org)
    auth_as(teacher)
    data = lab_zip({"find-the-service": (lab_meta(), lab_doc())},
                   extra_cards={"ports": (pack_meta("ports"), cards())})
    ids = load_zip(client, data, ["find-the-service", "ports"])

    auth_as(student)
    labs = client.get("/api/practice/labs").json()
    assert [(l["key"], l["tasks"], l["questions"], l["total_points"], l["machines"]) for l in labs] == [
        ("find-the-service", 2, 2, 30, 2)]
    assert [p["key"] for p in client.get("/api/learn/packs").json()] == ["ports"]
    assert client.get(f"/api/learn/packs/{ids['find-the-service']}").status_code == 404
    assert client.post(f"/api/learn/packs/{ids['find-the-service']}/attempts").status_code == 404

    lab = client.get(f"/api/practice/labs/{ids['find-the-service']}", params={"level": 1}).json()
    assert lab["shown_level"] == 1 and lab["level_name"] == "Novice"
    assert lab["lab_tasks"][0]["text"]["do"] == "nmap -sT 10.13.13.50"
    assert [(m["id"], m["ip"]) for m in lab["lab_machines"]] == [("kali", "10.13.13.10"), ("target", "10.13.13.50")]
    assert [(l["level"], l["hints"], l["environment"]) for l in lab["levels"]] == [
        (1, False, ""), (3, True, ""), (5, False, "")]
    expert = client.get(f"/api/practice/labs/{ids['find-the-service']}", params={"level": 5}).json()
    assert expert["lab_tasks"][0]["text"] == {} and expert["lab_tasks"][0]["title"] is None
    assert "sunshine" not in json.dumps(expert) and "22/tcp" not in json.dumps(lab)

    assert client.get(f"/api/practice/labs/{ids['find-the-service']}", params={"level": 6}).status_code == 422
    assert client.get(f"/api/practice/labs/{ids['ports']}").status_code == 404


def test_hidden_labs_are_gone_for_students(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    auth_as(teacher)
    ids = load_zip(client, lab_zip({"find-the-service": (lab_meta(), lab_doc())}), ["find-the-service"])
    assert client.put(f"/api/learn/library/{ids['find-the-service']}", json={"active": False}).status_code == 200
    auth_as(make_user(db, RoleType.player, org))
    assert client.get("/api/practice/labs").json() == []
    assert client.get(f"/api/practice/labs/{ids['find-the-service']}").status_code == 404


# ------------------------------------------------------------ run-facts + fact (randomized labs)

def fact_doc():
    """A lab whose answer is decided at start: a run-facts step runs a script on the
    target that prints key=value facts, and questions grade against them."""
    doc = lab_doc()
    doc["setup"] = [
        {"machine": "target", "do": "run-facts",
         "command": "/opt/labs/pick-service.sh", "facts": ["service", "port"]},
    ]
    doc["tasks"] = [
        {"id": "find-port", "title": "Find the open port",
         "goal": "Find the one open TCP port on {target_ip}.",
         "questions": [{"id": "port", "ask": "Which TCP port is open?", "fact": "port", "points": 10}]},
        {"id": "name-it", "title": "Name the service",
         "goal": "Name the service on {target_ip}.",
         "questions": [{"id": "service", "ask": "Which service is it?", "fact": "service", "points": 10}]},
    ]
    return doc


def test_run_facts_and_fact_questions_are_accepted():
    settings_, tasks, errors = check(fact_doc())
    assert errors == []
    step = settings_["setup"][0]
    assert step == {"machine": "target", "do": "run-facts",
                    "command": "/opt/labs/pick-service.sh", "facts": ["service", "port"]}
    assert [q.get("fact") for t in tasks for q in t["questions"]] == ["port", "service"]
    # A fact question is typed like any text answer (not the special flag kind).
    assert render_for_player(settings_, tasks, 1)["tasks"][0]["questions"][0]["kind"] == "text"


@pytest.mark.parametrize("change, message", [
    # A fact question must name a fact some run-facts step produces.
    (lambda d: d["tasks"][0]["questions"][0].update(fact="nope"),
     "is not produced by a run-facts step"),
    # A question gives exactly one of answers / answer_sha256 / flag / fact.
    (lambda d: d["tasks"][0]["questions"][0].update(answers=["22"]), "give one of answers"),
    # run-facts needs a non-empty, unique fact-name list.
    (lambda d: d["setup"][0].update(facts=[]), "facts must be"),
    (lambda d: d["setup"][0].update(facts=["port", "port"]), "facts must be"),
    (lambda d: d["setup"][0].update(facts=["Bad-Name"]), "facts must be"),
    # run-facts needs a command.
    (lambda d: d["setup"][0].pop("command"), "command must be"),
    # run-facts only runs on a target, never the attacker.
    (lambda d: d["setup"][0].update(machine="kali"), "nothing is set up on the attacker"),
])
def test_run_facts_and_fact_rejections(change, message):
    doc = fact_doc()
    change(doc)
    _, _, errors = check(doc)
    assert any(message in e for e in errors), errors


def test_lab_card_shows_my_last_and_best_finished_try(client, db, auth_as):
    from datetime import datetime, timedelta, timezone

    from app.models.practice import PracticeRun

    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    student = make_user(db, RoleType.player, org)
    other = make_user(db, RoleType.player, org)
    auth_as(teacher)
    ids = load_zip(client, lab_zip({"find-the-service": (lab_meta(), lab_doc())}), ["find-the-service"])
    lab_id = ids["find-the-service"]

    auth_as(student)
    assert client.get("/api/practice/labs").json()[0]["played"] is None

    start = datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc)

    def run(user, score, level, hours, state="stopped", ready=True):
        db.add(PracticeRun(
            user_id=user.id, content_pack_id=lab_id, pack_key="find-the-service", pack_version="1.0.0",
            title="Find the service", level=level, state=state, plan={}, score=score,
            created_at=start + timedelta(hours=hours), ready_at=start + timedelta(hours=hours) if ready else None,
            stopped_at=start + timedelta(hours=hours, minutes=40)))
        db.flush()

    run(student, 30, 1, 0)                 # best
    run(student, 20, 3, 2)                 # last finished
    run(student, 0, 2, 3, ready=False)     # never got going: not a try
    run(other, 25, 1, 4)                   # someone else's: never shown

    played = client.get("/api/practice/labs").json()[0]["played"]
    assert played["tries"] == 2 and played["last_score"] == 20 and played["best_score"] == 30
    assert played["last_level_name"] == "Competent"
    assert played["last_played_at"].startswith("2026-12-15T15:40")
    assert client.get(f"/api/practice/labs/{lab_id}").json()["played"]["tries"] == 2


def test_the_loader_works_outside_the_app():
    """The labs and learn repos run it on its own (tools/validate.py), with only app/ on the path."""
    import subprocess
    import sys
    from pathlib import Path
    app_dir = Path(__file__).resolve().parents[2]
    code = f"import sys; sys.path.insert(0, {str(app_dir)!r}); from services.learn import packs; packs.read_archive"
    done = subprocess.run([sys.executable, "-I", "-c", code], cwd="/", capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
