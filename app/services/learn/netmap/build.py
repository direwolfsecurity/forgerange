# app/services/learn/netmap/build.py
#
# A "build" map: students drag parts into zones and cable them. Goals are
# rules of fixed kinds; ForgeRange checks a student's board against them.
#
#   "fixed": [{"id": "internet", "kind": "internet", "name": "Internet", "at": [1, 1]}]
#   "parts": [{"id": "fw", "kind": "firewall", "name": "Firewall"}, ...]
#   "goals": [{"id": "dmz-web", "text": "The web server is in the DMZ.",
#              "rule": {"in_zone": {"devices": ["web"], "zone": "dmz"}}, "hint": "..."}]
#   "solution": {"at": {"fw": [4, 4], ...}, "links": [["internet", "rtr"], ...]}
#
# Rule kinds (a rule is an object with exactly one of these keys):
#   placed        ["a", "b"]                         these are on the map
#   in_zone       {"devices": [...], "zone": "dmz"}  each sits in that zone
#   linked        ["a", "b"]                         a cable between a and b
#   not_linked    ["a", "b"]                         no cable between them
#   plugs_into    {"devices": [...], "kind": "switch"}  each has a cable, and every
#                                                    cable goes to that kind (or kinds)
#   links         {"device": "fw", "min": 3, "max": 3}  how many cables it has
#   reaches       ["a", "b"]                         some path of cables joins them
#   only_through  {"from": "a", "to": "b", "via": "fw"}  joined, and every path goes through via
#   all / any     [rule, rule, ...]                  every one / at least one
#
# A board is {"at": {"fw": [4, 4], ...}, "links": [["fw", "sw"], ...]}.
# Fixed devices are always on it.

from __future__ import annotations

from .model import (
    COLS, DEFAULT_CHECKS, DEVICE_KINDS, MAX_CHECKS, MAX_GOALS, MAX_LINKS, MAX_PARTS, ROWS, SLUG, cell_ok,
    is_int, text_errors, zone_at,
)
from .readmap import check_zones

PART_KEYS = {"id", "kind", "name"}
FIXED_KEYS = {"id", "kind", "name", "at"}
GOAL_KEYS = {"id", "text", "rule", "hint", "points", "frameworks"}
RULE_KINDS = ("placed", "in_zone", "linked", "not_linked", "plugs_into", "links", "reaches",
              "only_through", "all", "any")
MAX_RULE_DEPTH = 3


# ------------------------------------------------------------ checking a build map

def _rule_errors(rule, devices: set[str], zones: set[str], spot: str, depth: int = 0) -> list[str]:
    if not isinstance(rule, dict) or len(rule) != 1:
        return [f"{spot}: a rule is an object with one of {list(RULE_KINDS)}"]
    (kind, arg), = rule.items()
    if kind not in RULE_KINDS:
        return [f"{spot}: unknown rule {kind!r}; use one of {list(RULE_KINDS)}"]

    def ids(value, low: int, high: int) -> list[str]:
        if not isinstance(value, list) or not low <= len(value) <= high or not all(isinstance(v, str) for v in value):
            return [f"{spot}: {kind} needs a list of {low} to {high} device ids"]
        return [f"{spot}: {kind}: {v!r} is not a part or fixed device" for v in value if v not in devices]

    if kind in ("all", "any"):
        if depth >= MAX_RULE_DEPTH:
            return [f"{spot}: rules nest at most {MAX_RULE_DEPTH} deep"]
        if not isinstance(arg, list) or not 1 <= len(arg) <= 12:
            return [f"{spot}: {kind} needs a list of 1 to 12 rules"]
        out: list[str] = []
        for sub in arg:
            out += _rule_errors(sub, devices, zones, spot, depth + 1)
        return out
    if kind == "placed":
        return ids(arg, 1, MAX_PARTS)
    if kind in ("linked", "not_linked", "reaches"):
        errors = ids(arg, 2, 2)
        if not errors and arg[0] == arg[1]:
            errors.append(f"{spot}: {kind} needs two different devices")
        return errors
    if kind == "in_zone":
        if not isinstance(arg, dict) or set(arg) != {"devices", "zone"}:
            return [f"{spot}: in_zone is {{\"devices\": [...], \"zone\": \"...\"}}"]
        errors = ids(arg["devices"], 1, MAX_PARTS)
        if arg["zone"] not in zones:
            errors.append(f"{spot}: in_zone: {arg['zone']!r} is not a zone")
        return errors
    if kind == "plugs_into":
        if not isinstance(arg, dict) or set(arg) != {"devices", "kind"}:
            return [f"{spot}: plugs_into is {{\"devices\": [...], \"kind\": \"switch\"}}"]
        errors = ids(arg["devices"], 1, MAX_PARTS)
        kinds = arg["kind"] if isinstance(arg["kind"], list) else [arg["kind"]]
        if not kinds or not all(k in DEVICE_KINDS for k in kinds):
            errors.append(f"{spot}: plugs_into kind must be one of {list(DEVICE_KINDS)} (or a list of them)")
        return errors
    if kind == "links":
        if not isinstance(arg, dict) or not {"device"} <= set(arg) <= {"device", "min", "max"}:
            return [f"{spot}: links is {{\"device\": \"fw\", \"min\": 3, \"max\": 3}}"]
        errors = ids([arg["device"]], 1, 1)
        low, high = arg.get("min", 0), arg.get("max", MAX_LINKS)
        if not (is_int(low) and is_int(high) and 0 <= low <= high <= MAX_LINKS):
            errors.append(f"{spot}: links min and max must be whole numbers, min first")
        return errors
    # only_through
    if not isinstance(arg, dict) or set(arg) != {"from", "to", "via"}:
        return [f"{spot}: only_through is {{\"from\": \"a\", \"to\": \"b\", \"via\": \"fw\"}}"]
    errors = ids([arg["from"], arg["to"], arg["via"]], 3, 3)
    if not errors and len({arg["from"], arg["to"], arg["via"]}) != 3:
        errors.append(f"{spot}: only_through needs three different devices")
    return errors


def check_build_shape(doc: dict, where: str, refs_check) -> tuple[dict, list[dict], list[str]]:
    """Check a build map. Returns (settings, goals, errors)."""
    errors: list[str] = []
    zones = check_zones(doc.get("zones"), errors, where)
    zone_ids = {z["id"] for z in zones}

    devices: dict[str, dict] = {}
    cells: dict[tuple[int, int], str] = {}
    fixed = doc.get("fixed", [])
    parts = doc.get("parts")
    if not isinstance(fixed, list) or len(fixed) > 10:
        errors.append(f"{where}: fixed must be a list of at most 10 devices")
        fixed = []
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
        errors.append(f"{where}: parts must be a list of 1 to {MAX_PARTS}")
        parts = []
    for group, items, keys in (("fixed", fixed, FIXED_KEYS), ("part", parts, PART_KEYS)):
        for index, item in enumerate(items):
            spot = f"{where} {group} {index + 1}"
            if not isinstance(item, dict):
                errors.append(f"{spot}: not an object")
                continue
            extra = set(item) - keys
            if extra:
                errors.append(f"{spot}: unknown fields {sorted(extra)}")
            did = item.get("id")
            if not isinstance(did, str) or not SLUG.match(did) or len(did) > 30:
                errors.append(f"{spot}: id must be lowercase words joined by dashes")
                continue
            if did in devices:
                errors.append(f"{spot}: id {did!r} is used twice")
            spot = f"{where} {group} {did}"
            if item.get("kind") not in DEVICE_KINDS:
                errors.append(f"{spot}: kind must be one of {list(DEVICE_KINDS)}")
            text_errors(item.get("name"), "name", 1, 30, errors, spot)
            if group == "fixed":
                if not cell_ok(item.get("at")):
                    errors.append(f"{spot}: at must be [column, row] inside the {COLS} x {ROWS} grid")
                elif tuple(item["at"]) in cells:
                    errors.append(f"{spot}: shares its spot with {cells[tuple(item['at'])]}")
                else:
                    cells[tuple(item["at"])] = did
            devices[did] = {k: item[k] for k in keys if k in item}
            devices[did]["fixed"] = group == "fixed"

    goals = doc.get("goals")
    clean: list[dict] = []
    if not isinstance(goals, list) or not 1 <= len(goals) <= MAX_GOALS:
        errors.append(f"{where}: goals must be a list of 1 to {MAX_GOALS}")
        goals = []
    seen: set[str] = set()
    for index, goal in enumerate(goals):
        spot = f"{where} goal {index + 1}"
        if not isinstance(goal, dict):
            errors.append(f"{spot}: not an object")
            continue
        extra = set(goal) - GOAL_KEYS
        if extra:
            errors.append(f"{spot}: unknown fields {sorted(extra)}")
        gid = goal.get("id")
        if not isinstance(gid, str) or not SLUG.match(gid) or len(gid) > 64:
            errors.append(f"{spot}: id must be lowercase words joined by dashes")
            continue
        if gid in seen:
            errors.append(f"{spot}: id {gid!r} is used twice")
        seen.add(gid)
        spot = f"{where} goal {gid}"
        text_errors(goal.get("text"), "text", 5, 300, errors, spot)
        text_errors(goal.get("hint"), "hint", 1, 400, errors, spot, required=False)
        points = goal.get("points", 1)
        if not is_int(points) or not 1 <= points <= 5:
            errors.append(f"{spot}: points must be a whole number from 1 to 5")
        refs_check(goal.get("frameworks"), errors, spot)
        errors += _rule_errors(goal.get("rule"), set(devices), zone_ids, spot)
        clean.append({k: goal[k] for k in ("id", "text", "rule", "hint", "points", "frameworks") if k in goal})

    checks = doc.get("checks", DEFAULT_CHECKS)
    if not is_int(checks) or not 1 <= checks <= MAX_CHECKS:
        errors.append(f"{where}: checks must be a whole number from 1 to {MAX_CHECKS}")
    text_errors(doc.get("explain"), "explain", 1, 1500, errors, where, required=False)

    settings = {"mode": "build", "zones": zones, "fixed": [d for d in fixed if isinstance(d, dict)],
                "parts": [p for p in parts if isinstance(p, dict)], "checks": checks}
    if doc.get("explain"):
        settings["explain"] = doc["explain"]
    if errors:
        return settings, clean, errors

    solution = doc.get("solution")
    board_errors = board_problems(settings, solution)
    if board_errors:
        errors += [f"{where} solution: {e}" for e in board_errors]
        return settings, clean, errors
    settings["solution"] = {"at": solution["at"], "links": solution["links"]}
    results = evaluate(settings, clean, solution)
    for goal in clean:
        if not results[goal["id"]]:
            errors.append(f"{where} goal {goal['id']}: the solution does not meet it")
    empty = evaluate(settings, clean, {"at": {}, "links": []})
    if all(empty.values()):
        errors.append(f"{where}: an empty map already meets every goal")
    return settings, clean, errors


# ------------------------------------------------------------ boards

def board_problems(settings: dict, board) -> list[str]:
    """Is this a board ForgeRange can read? (Not: is it right.)"""
    if not isinstance(board, dict) or set(board) != {"at", "links"}:
        return ["a board is {\"at\": {...}, \"links\": [...]}"]
    at, links = board["at"], board["links"]
    parts = {p["id"] for p in settings["parts"]}
    fixed = {d["id"]: tuple(d["at"]) for d in settings.get("fixed", [])}
    if not isinstance(at, dict) or not isinstance(links, list) or len(links) > MAX_LINKS:
        return ["at must be an object and links a list of at most 80"]
    errors: list[str] = []
    cells: dict[tuple[int, int], str] = {cell: did for did, cell in fixed.items()}
    for did, cell in at.items():
        if did not in parts:
            errors.append(f"{did!r} is not a part")
        elif not cell_ok(cell):
            errors.append(f"{did}: at must be [column, row] inside the grid")
        elif tuple(cell) in cells:
            errors.append(f"{did} and {cells[tuple(cell)]} are in the same spot")
        else:
            cells[tuple(cell)] = did
    on_board = set(at) | set(fixed)
    pairs: set[frozenset] = set()
    for link in links:
        if (not isinstance(link, list) or len(link) != 2 or not all(isinstance(x, str) for x in link)
                or link[0] == link[1]):
            errors.append("a cable is [\"device-a\", \"device-b\"]")
            break
        if not set(link) <= on_board:
            errors.append(f"a cable {link} goes to a device that is not on the map")
            break
        pair = frozenset(link)
        if pair in pairs:
            errors.append(f"{link[0]} and {link[1]} are cabled twice")
            break
        pairs.add(pair)
    return errors


class Board:
    def __init__(self, settings: dict, board: dict):
        self.kinds = {d["id"]: d["kind"] for d in [*settings.get("fixed", []), *settings["parts"]]}
        self.at = {d["id"]: tuple(d["at"]) for d in settings.get("fixed", [])}
        self.at.update({k: tuple(v) for k, v in board["at"].items()})
        self.zones = settings["zones"]
        self.near: dict[str, set[str]] = {d: set() for d in self.at}
        for a, b in board["links"]:
            self.near[a].add(b)
            self.near[b].add(a)

    def placed(self, did: str) -> bool:
        return did in self.at

    def zone(self, did: str) -> str | None:
        return zone_at(self.zones, self.at[did]) if did in self.at else None

    def linked(self, a: str, b: str) -> bool:
        return b in self.near.get(a, set())

    def reaches(self, a: str, b: str, avoid: str | None = None) -> bool:
        if a not in self.at or b not in self.at:
            return False
        seen = {a} | ({avoid} if avoid else set())
        todo = [a]
        while todo:
            here = todo.pop()
            if here == b:
                return True
            for there in self.near[here]:
                if there not in seen:
                    seen.add(there)
                    todo.append(there)
        return False


def _meets(board: Board, rule: dict) -> bool:
    (kind, arg), = rule.items()
    if kind == "all":
        return all(_meets(board, sub) for sub in arg)
    if kind == "any":
        return any(_meets(board, sub) for sub in arg)
    if kind == "placed":
        return all(board.placed(d) for d in arg)
    if kind == "in_zone":
        return all(board.zone(d) == arg["zone"] for d in arg["devices"])
    if kind == "linked":
        return board.linked(arg[0], arg[1])
    if kind == "not_linked":
        return board.placed(arg[0]) and board.placed(arg[1]) and not board.linked(arg[0], arg[1])
    if kind == "plugs_into":
        kinds = arg["kind"] if isinstance(arg["kind"], list) else [arg["kind"]]
        return all(board.placed(d) and board.near[d] and all(board.kinds[n] in kinds for n in board.near[d])
                   for d in arg["devices"])
    if kind == "links":
        count = len(board.near.get(arg["device"], ()))
        return board.placed(arg["device"]) and arg.get("min", 0) <= count <= arg.get("max", MAX_LINKS)
    if kind == "reaches":
        return board.reaches(arg[0], arg[1])
    # only_through
    return (board.reaches(arg["from"], arg["to"])
            and not board.reaches(arg["from"], arg["to"], avoid=arg["via"]))


def evaluate(settings: dict, goals: list[dict], board: dict) -> dict[str, bool]:
    """Which goals this board meets. The board must have passed board_problems."""
    real = Board(settings, board)
    return {goal["id"]: _meets(real, goal["rule"]) for goal in goals}
