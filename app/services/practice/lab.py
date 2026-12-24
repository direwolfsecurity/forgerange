# app/services/practice/lab.py
#
# A Practice lab from the labs repo (packs/lab/<id>/lab.json): which VMs it
# needs, what is set up on them after they boot, and the tasks with their
# questions. Pure functions: no database, no clock, no Proxmox.
#
#   {
#     "objective": "Something on {network} offers remote access. Find it ...",
#     "intro": "You have a Kali box and one target on a private network.",
#     "machines": [
#       {"id": "kali", "role": "attacker", "template": "practice-kali"},
#       {"id": "target", "role": "target", "template": "practice-target"}
#     ],
#     "setup": [
#       {"machine": "target", "do": "user", "name": "bob", "password": "sunshine"},
#       {"machine": "target", "do": "flag", "id": "user-flag", "path": "/home/bob/flag.txt", "owner": "bob"}
#     ],
#     "hint_levels": [2, 3],
#     "tasks": [
#       {"id": "find-port", "title": "Find the open port",
#        "goal": "Find the port the target's service listens on.",
#        "tool": "Use nmap from your Kali box.",
#        "do": "nmap -sT {target_ip}",
#        "expect": "A line under PORT that says open, with a service name.",
#        "hint": "nmap lists open ports in the PORT column.",
#        "questions": [
#          {"id": "port", "ask": "Which port is open?", "answers": ["22", "22/tcp"], "points": 10},
#          {"id": "service", "ask": "Which service?", "answer_sha256": ["<sha256 of 'ssh'>"], "points": 5},
#          {"id": "flag", "ask": "What is in flag.txt?", "flag": "user-flag", "points": 20}
#        ]}
#     ]
#   }
#
# THE INSTRUCTION MARKUP (Dreyfus levels). A task is written once, in parts.
# The level the student picks decides which parts they see:
#
#   level 1 Novice              goal + tool + do (the exact command) + expect
#   level 3 Competent           goal                   (+ hint button if 3 is in hint_levels)
#   level 5 Expert              no task text: the lab objective, then the questions
#
# The Competent hint gives the tool line, then the hint text.
#
# Levels 2 (Advanced beginner: goal + tool + hint) and 4 (Proficient: goal) were
# offered until 2026-12-24. Nobody can start them any more, but old runs keep
# their level and name, so they still render.
#
# THE ENVIRONMENT. A lab can also say what changes around the target at levels
# 3 and 5 ("environment", see app/services/practice/environment.py).
#
# The questions and points are the same at every level. A hint halves the
# task's points (scoring is in a later step, not here).
#
# ANSWERS IN A PUBLIC REPO. The labs repo is public, so a question can give
# answer_sha256 instead of answers: the SHA-256 (hex) of each right answer
# after normalize_answer(). Students reading GitHub see only the hashes. A
# lab user can likewise get password_hash (a Linux crypt hash, $6$ or $y$)
# instead of password. Flags are made per student, so they never are in a repo.
#
# ADDRESSES. Every lab runs alone on its own private bridge, so the addresses
# are always the same: the network is 10.13.13.0/24, the attacker is .10 and
# the targets are .50, .51, ... in the order they are listed. {network} and
# {<machine id>_ip} in any text are filled in from these.

from __future__ import annotations

import hashlib
import ipaddress
import re

from app.services.practice.environment import PORT_FACT, check_environment, describe_level, hides_target

LEVELS = (1, 2, 3, 4, 5)            # every level a run can have
OFFERED_LEVELS = (1, 3, 5)          # the ones a student can pick
LEVEL_NAMES = {1: "Novice", 2: "Advanced beginner", 3: "Competent", 4: "Proficient", 5: "Expert"}
DEFAULT_HINT_LEVELS = [2, 3]

# Which task parts each level shows (hints are decided by hint_levels).
LEVEL_PARTS = {
    1: ("goal", "tool", "do", "expect"),
    2: ("goal", "tool"),
    3: ("goal",),
    4: ("goal",),
    5: (),
}

NETWORK = ipaddress.IPv4Network("10.13.13.0/24")
ATTACKER_HOST = 10
FIRST_TARGET_HOST = 50

MAX_TASKS = 30
MAX_QUESTIONS_PER_TASK = 10
MAX_TARGETS = 5
MAX_ANSWERS = 10

LAB_KEYS = {"objective", "intro", "machines", "setup", "environment", "hint_levels", "tasks"}
MACHINE_KEYS = {"id", "role", "template"}
TASK_KEYS = {"id", "title", "goal", "tool", "do", "expect", "hint", "frameworks", "questions"}
QUESTION_KEYS = {"id", "ask", "answers", "answer_sha256", "flag", "fact", "points", "frameworks"}
SETUP_KEYS = {
    "user": {"machine", "do", "name", "password", "password_hash"},
    "flag": {"machine", "do", "id", "path", "owner"},
    "run-facts": {"machine", "do", "command", "facts"},
}
MAX_FACTS = 20

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MACHINE_ID = re.compile(r"^[a-z][a-z0-9]{0,15}$")          # no dashes: it is used in {target_ip}
TEMPLATE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINUX_USER = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
FILE_PATH = re.compile(r"^/[A-Za-z0-9._/-]{1,200}$")
HTML_TAG = re.compile(r"<\s*[A-Za-z!/]")
PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
FACT_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")               # a run-facts fact key, e.g. port, service
CRYPT_HASH = re.compile(r"^\$(6|y)\$[./A-Za-z0-9$=]{20,200}$")   # sha512-crypt or yescrypt


# ------------------------------------------------------------ small checks

def _text(value, name: str, low: int, high: int, errors: list[str], where: str, required: bool = True) -> None:
    if value is None:
        if required:
            errors.append(f"{where}: {name} is missing")
        return
    if not isinstance(value, str) or not (low <= len(value) <= high):
        errors.append(f"{where}: {name} must be text, {low} to {high} characters")
    elif HTML_TAG.search(value):
        errors.append(f"{where}: {name} has an HTML tag; use plain text")


def _whole(value, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _placeholders(text, names: set[str], errors: list[str], where: str) -> None:
    """Every {name} in the text must be one we can fill in."""
    if not isinstance(text, str):
        return
    text = text.replace("{{", "").replace("}}", "")   # {{ and }} are a plain { and }
    for name in PLACEHOLDER.findall(text):
        if name not in names:
            errors.append(f"{where}: {{{name}}} is not known. Use {', '.join('{' + n + '}' for n in sorted(names))}")
    rest = PLACEHOLDER.sub("", text)
    if "{" in rest or "}" in rest:
        errors.append(f"{where}: a {{ or }} that is not a {{name}}")


# ------------------------------------------------------------ addresses

def lab_addresses(machines: list[dict]) -> dict[str, str]:
    """The values for {network} and {<id>_ip}. Same for every run of a lab."""
    values = {"network": str(NETWORK)}
    target_host = FIRST_TARGET_HOST
    for machine in machines:
        if machine["role"] == "attacker":
            host = ATTACKER_HOST
        else:
            host = target_host
            target_host += 1
        values[f"{machine['id']}_ip"] = str(NETWORK.network_address + host)
    return values


def fill(text: str | None, values: dict[str, str]) -> str | None:
    if text is None:
        return None
    parts = text.split("{{")
    parts = [part.replace("}}", "\x00") for part in parts]
    filled = [PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), part) for part in parts]
    return "{".join(filled).replace("\x00", "}")


def normalize_answer(text: str) -> str:
    """How a typed answer is compared: no outside spaces, one space inside, not case-sensitive."""
    return " ".join((text or "").casefold().split())


def answer_hash(text: str) -> str:
    """The answer_sha256 of an answer (labs repo: tools/hash_answer.py does the same)."""
    return hashlib.sha256(normalize_answer(text).encode("utf-8")).hexdigest()


# ------------------------------------------------------------ checking a pack

def _check_machines(machines, errors: list[str], where: str) -> list[dict]:
    if not isinstance(machines, list) or not 2 <= len(machines) <= MAX_TARGETS + 1:
        errors.append(f"{where}: machines must be a list: one attacker and 1 to {MAX_TARGETS} targets")
        return []
    clean: list[dict] = []
    seen: set[str] = set()
    attackers = 0
    for index, machine in enumerate(machines):
        spot = f"{where} machine {index + 1}"
        if not isinstance(machine, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(machine) - MACHINE_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        mid = machine.get("id")
        if not isinstance(mid, str) or not MACHINE_ID.match(mid):
            errors.append(f"{spot}: id must be one lowercase word, like kali or target (no dashes)")
            continue
        if mid in seen:
            errors.append(f"{spot}: id {mid!r} is used twice")
            continue
        seen.add(mid)
        role = machine.get("role")
        if role not in ("attacker", "target"):
            errors.append(f"{spot}: role must be attacker or target")
            continue
        attackers += role == "attacker"
        template = machine.get("template")
        if not isinstance(template, str) or not TEMPLATE.match(template) or len(template) > 64:
            errors.append(f"{spot}: template must be a Proxmox template name, like practice-target")
            continue
        clean.append({"id": mid, "role": role, "template": template})
    if attackers != 1:
        errors.append(f"{where}: machines need exactly one attacker (the student's Kali box)")
    return clean


def _check_setup(setup, machines: list[dict], errors: list[str], where: str) -> tuple[list[dict], set[str], set[str]]:
    """Returns (steps, flag ids, fact names)."""
    if setup is None:
        return [], set(), set()
    if not isinstance(setup, list) or len(setup) > 30:
        errors.append(f"{where}: setup must be a list (at most 30 steps)")
        return [], set(), set()
    targets = {m["id"] for m in machines if m["role"] == "target"}
    users: dict[str, set[str]] = {}
    flags: set[str] = set()
    facts: set[str] = set()
    clean: list[dict] = []
    for index, step in enumerate(setup):
        spot = f"{where} setup {index + 1}"
        if not isinstance(step, dict) or step.get("do") not in SETUP_KEYS:
            errors.append(f"{spot}: needs do: user, flag or run-facts")
            continue
        extra = set(step) - SETUP_KEYS[step["do"]]
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        machine = step.get("machine")
        if machine not in targets:
            errors.append(f"{spot}: machine must be one of the targets ({', '.join(sorted(targets))}); "
                          "nothing is set up on the attacker")
            continue
        if step["do"] == "user":
            name = step.get("name")
            if not isinstance(name, str) or not LINUX_USER.match(name) or name == "root":
                errors.append(f"{spot}: name must be a Linux user name like bob (not root)")
                continue
            # v1: one password for everyone, set by the lab. A later version can pick one from a wordlist.
            if ("password" in step) == ("password_hash" in step):
                errors.append(f"{spot}: give either password or password_hash (a Linux crypt hash)")
                continue
            out_step = {"machine": machine, "do": "user", "name": name}
            if "password" in step:
                _text(step.get("password"), "password", 1, 64, errors, spot)
                out_step["password"] = step.get("password")
            elif not isinstance(step["password_hash"], str) or not CRYPT_HASH.match(step["password_hash"]):
                errors.append(f"{spot}: password_hash must be a Linux crypt hash starting $6$ or $y$ "
                              "(make one with: openssl passwd -6)")
                continue
            else:
                out_step["password_hash"] = step["password_hash"]
            users.setdefault(machine, set()).add(name)
            clean.append(out_step)
        elif step["do"] == "run-facts":
            command = step.get("command")
            if not isinstance(command, str) or not 1 <= len(command) <= 300 or HTML_TAG.search(command):
                errors.append(f"{spot}: command must be plain text, 1 to 300 characters")
                continue
            fact_list = step.get("facts")
            if (not isinstance(fact_list, list) or not 1 <= len(fact_list) <= MAX_FACTS
                    or not all(isinstance(f, str) and FACT_NAME.match(f) for f in fact_list)
                    or len(set(fact_list)) != len(fact_list)):
                errors.append(f"{spot}: facts must be 1 to {MAX_FACTS} unique fact names "
                              "(lowercase, like port or service)")
                continue
            facts.update(fact_list)
            clean.append({"machine": machine, "do": "run-facts", "command": command, "facts": list(fact_list)})
        else:
            fid = step.get("id")
            if not isinstance(fid, str) or not SLUG.match(fid) or len(fid) > 64:
                errors.append(f"{spot}: id must be lowercase words joined by dashes")
                continue
            if fid in flags:
                errors.append(f"{spot}: flag id {fid!r} is used twice")
                continue
            path = step.get("path")
            if not isinstance(path, str) or not FILE_PATH.match(path) or ".." in path.split("/"):
                errors.append(f"{spot}: path must be a full file path like /home/bob/flag.txt")
                continue
            owner = step.get("owner")
            if owner is not None and owner != "root" and owner not in users.get(machine, set()):
                errors.append(f"{spot}: owner {owner!r} must be root or a user made earlier in setup on {machine}")
                continue
            flags.add(fid)
            step_out = {"machine": machine, "do": "flag", "id": fid, "path": path}
            if owner is not None:
                step_out["owner"] = owner
            clean.append(step_out)
    return clean, flags, facts


def _check_question(question, flags: set[str], facts: set[str], names: set[str], errors: list[str], where: str,
                    refs_check, seen: set[str]) -> dict | None:
    if not isinstance(question, dict):
        errors.append(f"{where}: not an object")
        return None
    extra = set(question) - QUESTION_KEYS
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")
    qid = question.get("id")
    if not isinstance(qid, str) or not SLUG.match(qid) or len(qid) > 64:
        errors.append(f"{where}: id must be lowercase words joined by dashes")
        return None
    if qid in seen:
        errors.append(f"{where}: question id {qid!r} is used twice in this lab")
        return None
    seen.add(qid)
    spot = f"{where.rsplit(' question ', 1)[0]} question {qid}"
    _text(question.get("ask"), "ask", 5, 300, errors, spot)
    _placeholders(question.get("ask"), names, errors, f"{spot} ask")
    points = question.get("points", 10)
    if not _whole(points, 1, 100):
        errors.append(f"{spot}: points must be a whole number from 1 to 100")
    refs_check(question.get("frameworks"), errors, spot)
    kinds = [k for k in ("answers", "answer_sha256", "flag", "fact") if k in question]
    if len(kinds) != 1:
        errors.append(f"{spot}: give one of answers (right answers), answer_sha256 (their hashes), "
                      "flag (a flag id from setup) or fact (a fact from a run-facts step)")
        return None
    out = {"id": qid, "ask": question.get("ask"), "points": points}
    if kinds == ["flag"]:
        if question["flag"] not in flags:
            errors.append(f"{spot}: flag {question['flag']!r} is not a flag made in setup")
            return None
        out["flag"] = question["flag"]
    elif kinds == ["fact"]:
        if question["fact"] not in facts:
            errors.append(f"{spot}: fact {question['fact']!r} is not produced by a run-facts step in setup")
            return None
        out["fact"] = question["fact"]
    elif kinds == ["answer_sha256"]:
        hashes = question["answer_sha256"]
        if (not isinstance(hashes, list) or not 1 <= len(hashes) <= MAX_ANSWERS
                or not all(isinstance(h, str) and SHA256_HEX.match(h) for h in hashes)):
            errors.append(f"{spot}: answer_sha256 must be a list of 1 to {MAX_ANSWERS} SHA-256 hashes "
                          "(64 lowercase hex characters)")
            return None
        out["answer_sha256"] = hashes
    else:
        answers = question["answers"]
        if (not isinstance(answers, list) or not 1 <= len(answers) <= MAX_ANSWERS
                or not all(isinstance(a, str) and 1 <= len(a.strip()) <= 100 for a in answers)):
            errors.append(f"{spot}: answers must be a list of 1 to {MAX_ANSWERS} short texts")
            return None
        out["answers"] = answers
    if question.get("frameworks"):
        out["frameworks"] = question["frameworks"]
    return out


def _check_port_answer(question: dict, environment: dict | None, errors: list[str], where: str) -> None:
    """A lab whose port moves can't have the normal port as a fixed answer."""
    if not environment or not isinstance(environment["port"], int):
        return
    port = str(environment["port"])
    fixed = {normalize_answer(a) for a in question.get("answers") or []}
    hashed = {h.lower() for h in question.get("answer_sha256") or []}
    if any(text in fixed or answer_hash(text) in hashed for text in (port, f"{port}/tcp")):
        errors.append(f"{where}: the answer is port {port}, but this lab's environment moves that port. "
                      f"Use \"fact\": \"{PORT_FACT}\" instead")


def check_lab(doc, folder: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    """Check lab.json. Returns (settings, tasks, errors).

    refs_check(value, errors, where) checks a "frameworks" list (shared with
    the other pack types, see app/services/learn/packs.py).
    """
    where = f"{folder}/lab.json"
    if not isinstance(doc, dict):
        return {}, [], [f"{where}: not a JSON object"]
    errors: list[str] = []
    extra = set(doc) - LAB_KEYS
    if extra:
        errors.append(f"{where}: unknown fields {sorted(extra)}")

    machines = _check_machines(doc.get("machines"), errors, where)
    names = set(lab_addresses(machines)) if machines else {"network"}
    _text(doc.get("objective"), "objective", 10, 600, errors, where)
    _placeholders(doc.get("objective"), names, errors, f"{where} objective")
    _text(doc.get("intro"), "intro", 1, 1500, errors, where, required=False)
    _placeholders(doc.get("intro"), names, errors, f"{where} intro")
    setup, flags, facts = _check_setup(doc.get("setup"), machines, errors, where)
    environment = check_environment(doc.get("environment"), facts=facts, errors=errors, where=where,
                                    targets={m["id"] for m in machines if m["role"] == "target"})
    if environment:
        facts = facts | {PORT_FACT}
        # Expert shows the objective, the intro and the questions, but not the target's address.
        shown = [("objective", doc.get("objective")), ("intro", doc.get("intro"))]
        shown += [("question " + str(q.get("id")), q.get("ask"))
                  for t in doc.get("tasks") or [] if isinstance(t, dict)
                  for q in t.get("questions") or [] if isinstance(q, dict)]
        for name, text in shown:
            if isinstance(text, str) and f"{{{environment['machine']}_ip}}" in text:
                errors.append(f"{where} {name}: shows the target's address, which Expert students have to find. "
                              "Say it another way")

    hint_levels = doc.get("hint_levels", DEFAULT_HINT_LEVELS)
    if (not isinstance(hint_levels, list) or len(set(hint_levels)) != len(hint_levels)
            or not all(_whole(level, 1, 4) for level in hint_levels)):
        errors.append(f"{where}: hint_levels must be a list of levels from 1 to 4 (expert gets no hints)")
        hint_levels = DEFAULT_HINT_LEVELS

    tasks = doc.get("tasks")
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= MAX_TASKS:
        errors.append(f"{where}: tasks must be a list of 1 to {MAX_TASKS}")
        return {}, [], errors

    task_ids: set[str] = set()
    question_ids: set[str] = set()
    clean: list[dict] = []
    for index, task in enumerate(tasks):
        spot = f"{where} task {index + 1}"
        if not isinstance(task, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(task) - TASK_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        tid = task.get("id")
        if not isinstance(tid, str) or not SLUG.match(tid) or len(tid) > 64:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
            continue
        if tid in task_ids:
            errors.append(f"{spot}: id {tid!r} is used twice")
            continue
        task_ids.add(tid)
        spot = f"{where} task {tid}"
        _text(task.get("title"), "title", 1, 80, errors, spot)
        _text(task.get("goal"), "goal", 5, 500, errors, spot)
        for part, high in (("tool", 300), ("do", 300), ("expect", 300), ("hint", 400)):
            _text(task.get(part), part, 1, high, errors, spot, required=False)
        for part in ("goal", "tool", "do", "expect", "hint"):
            _placeholders(task.get(part), names, errors, f"{spot} {part}")
        refs_check(task.get("frameworks"), errors, spot)
        questions = task.get("questions")
        if not isinstance(questions, list) or not 1 <= len(questions) <= MAX_QUESTIONS_PER_TASK:
            errors.append(f"{spot}: questions must be a list of 1 to {MAX_QUESTIONS_PER_TASK}")
            continue
        clean_questions = []
        for qindex, question in enumerate(questions):
            out = _check_question(question, flags, facts, names, errors, f"{spot} question {qindex + 1}",
                                  refs_check, question_ids)
            if out is not None:
                _check_port_answer(out, environment, errors, f"{spot} question {out['id']}")
                clean_questions.append(out)
        item = {k: task[k] for k in ("id", "title", "goal", "tool", "do", "expect", "hint", "frameworks")
                if k in task}
        item["questions"] = clean_questions
        clean.append(item)

    settings = {"objective": doc.get("objective"), "machines": machines, "setup": setup,
                "hint_levels": sorted(hint_levels)}
    if doc.get("intro"):
        settings["intro"] = doc["intro"]
    if environment:
        settings["environment"] = environment
    return settings, clean, errors


# ------------------------------------------------------------ what a player sees

def hint_parts(task: dict, level: int) -> list[str]:
    """What a hint gives. At Competent the tool line comes first: no other level
    a student can pick shows it without the command."""
    parts = [task.get("tool") if level == 3 else None, task.get("hint")]
    return [part for part in parts if part]


def machines_for_player(machines: list[dict], environment: dict | None, level: int) -> list[dict]:
    """The lab's machines. ip is None for the targets when finding them is part of the lab."""
    values = lab_addresses(machines)
    hidden = hides_target(environment, level)
    return [{"id": m["id"], "role": m["role"],
             "ip": None if hidden and m["role"] == "target" else values[f"{m['id']}_ip"]} for m in machines]


def render_for_player(settings: dict, tasks: list[dict], level: int) -> dict:
    """The lab's text at one Dreyfus level, addresses filled in.

    Never holds answers, flag ids, setup or hint text: a hint is only
    "available" here; its text is given out (and its cost counted) when the
    student asks for it.
    """
    if level not in LEVELS:
        raise ValueError("level must be 1 to 5")
    values = lab_addresses(settings.get("machines") or [])
    environment = settings.get("environment")
    parts = LEVEL_PARTS[level]
    hint_ok = level in (settings.get("hint_levels") or [])
    out_tasks = []
    for task in tasks:
        shown = {part: fill(task[part], values) for part in parts if task.get(part)}
        out_tasks.append({
            "id": task["id"],
            # Expert: no titles either, they say what to do.
            "title": task["title"] if level < 5 else None,
            "text": shown,
            "hint_available": bool(hint_ok and hint_parts(task, level)),
            "questions": [{"id": q["id"], "ask": fill(q["ask"], values), "points": q["points"],
                           "kind": "flag" if "flag" in q else "text"} for q in task["questions"]],
        })
    return {
        "level": level,
        "level_name": LEVEL_NAMES[level],
        "objective": fill(settings.get("objective"), values),
        "intro": fill(settings.get("intro"), values),
        "environment": describe_level(environment, level),
        "machines": machines_for_player(settings.get("machines") or [], environment, level),
        "tasks": out_tasks,
        "total_points": sum(q["points"] for task in tasks for q in task["questions"]),
    }
