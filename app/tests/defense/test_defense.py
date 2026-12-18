"""Defense events: CCDC-style scoring from the service checker's rounds.
25% of a service's weight per level reached; only clock rounds after the
start count; the white cell adjusts with a reason and can hide the board."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.models.enums import RoleType
from app.models.event import Event
from app.models.event_team import EventTeam
from app.routes import defense as defense_routes
from app.services import checker_feed, checker_live, defense as score

from ..paths.helpers import make_org, make_team, make_user


# ------------------------------------------------------------ pure parts

def test_points_are_a_quarter_per_level():
    w = Decimal("10")
    assert [score.points_for(w, n) for n in range(6)] == [
        Decimal("0.00"), Decimal("2.50"), Decimal("5.00"), Decimal("7.50"), Decimal("10.00"), Decimal("10.00")]
    assert score.points_for(Decimal("15"), 3) == Decimal("11.25")


def test_weights_event_then_defaults_then_ten():
    assert score.weight_for({}, "specialty", "acme-plc") == Decimal("15")
    assert score.weight_for({"website": 20}, "website", "website") == Decimal("20")
    assert score.weight_for({}, "", "something-new") == Decimal("10")


def test_only_clock_rounds_after_the_start_count():
    class D:
        first_round = 5
        ended_at = None
    assert score.scored(D, {"round": 6, "reason": "clock", "started": "2026-12-18T10:00:00Z"})
    assert not score.scored(D, {"round": 5, "reason": "clock"})
    assert not score.scored(D, {"round": 7, "reason": "by hand"})


def test_problem_is_the_first_level_that_failed():
    result = {"levels": [{"name": "ping", "state": "pass", "detail": "ok"},
                         {"name": "handshake", "state": "fail", "detail": "port 80 closed"},
                         {"name": "health", "state": "not reached"}]}
    assert score.problem_of(result) == "handshake: port 80 closed"


# ------------------------------------------------------------ a fake checker

class FakeChecker:
    """Answers like the checker: a round counter, a clock, rounds with results."""

    def __init__(self):
        self.round = 3
        self.running = False
        self.rounds: dict[int, dict] = {}
        self.levels = {("Acme", "website"): 4, ("Acme", "dns"): 2, ("Zeta", "website"): 1}

    def _round(self, reason):
        self.round += 1
        results = [{"team": t, "service": s, "check_file": f"{s}.json", "level": lvl, "max_level": 4,
                    "address": "192.0.2.1", "levels": [] if lvl == 4 else
                    [{"name": "health", "state": "fail", "detail": "page did not load"}]}
                   for (t, s), lvl in self.levels.items()]
        data = {"round": self.round, "reason": reason, "started": datetime.now(timezone.utc).isoformat(),
                "results": results}
        self.rounds[self.round] = data
        return data

    def call(self, method, path, body=None, timeout=15):
        if path == "/v1/services":
            return {"teams": 2, "services": 3}
        if path == "/v1/clock":
            self.running = body["running"]
            return {"running": self.running, "round": self.round, "round_minutes": body.get("round_minutes", 15)}
        if path == "/v1/rounds" and method == "POST":
            return self._round("by hand")
        if path.startswith("/v1/rounds?since="):
            since = int(path.split("=")[1])
            return [{"round": n, "reason": d["reason"], "started": d["started"]}
                    for n, d in self.rounds.items() if n > since]
        if path.startswith("/v1/rounds/"):
            return self.rounds[int(path.rsplit("/", 1)[1])]
        raise AssertionError(path)


@pytest.fixture
def checker(monkeypatch):
    fake = FakeChecker()
    monkeypatch.setattr(checker_feed, "configured", lambda: True)
    monkeypatch.setattr(checker_feed, "call", fake.call)
    monkeypatch.setattr(defense_routes, "build_services", lambda db, path_id, class_id, user: ({"teams": []}, []))
    monkeypatch.setattr(checker_live, "merged", lambda db, services: (services, []))
    monkeypatch.setattr(score, "PULL_EVERY_SECONDS", 0)
    return fake


@pytest.fixture
def world(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    eve = make_user(db, RoleType.player, org)
    acme = make_team(db, org, alice, name="Acme")
    zeta = make_team(db, org, eve, name="Zeta")
    event = Event(name="Winter defense", org_id=org.id)
    db.add(event)
    db.flush()
    for team in (acme, zeta):
        db.add(EventTeam(event_id=event.id, team_id=team.id))
    db.flush()
    return {"org": org, "teacher": teacher, "alice": alice, "eve": eve, "acme": acme, "zeta": zeta, "event": event}


def _base(world):
    return f"/api/events/{world['event'].id}/defense"


def _set_up(client, auth_as, world, db):
    from app.models.path import ContentPath
    path = ContentPath(path_key=f"p-{world["event"].id.hex[:6]}", title="Ladder", version="1.0.0", source="upload")
    db.add(path)
    db.flush()
    auth_as(world["teacher"])
    answer = client.put(_base(world), json={"path_id": str(path.id), "round_minutes": 5, "weights": {"dns": 20}})
    assert answer.status_code == 200, answer.text
    return answer.json()


# ------------------------------------------------------------ the whole event

def test_dry_run_is_never_scored_and_start_scores_clock_rounds(client, auth_as, world, db, checker):
    setup = _set_up(client, auth_as, world, db)
    assert setup["state"] == "setup" and setup["weights"]["dns"] == 20 and setup["weights"]["website"] == 10

    dry = client.post(_base(world) + "/dry-run").json()
    assert {(c["team"], c["service"], c["level"]) for c in dry["cells"]} == {
        ("Acme", "website", 4), ("Acme", "dns", 2), ("Zeta", "website", 1)}

    started = client.post(_base(world) + "/start").json()
    assert started["state"] == "running" and checker.running
    assert client.post(_base(world) + "/start").status_code == 409
    # Weights are fixed now.
    assert client.put(_base(world), json={"weights": {"dns": 5}}).status_code == 409

    checker._round("clock")
    checker._round("by hand")          # a round by hand during the event is not scored
    checker._round("clock")
    board = client.get(_base(world) + "/board").json()
    assert board["rounds"] == 2
    acme, zeta = board["teams"]
    assert acme["name"] == "Acme" and acme["rank"] == 1
    # website 10 x 4/4 + dns 20 x 2/4, twice.
    assert acme["service_points"] == 40.0 and acme["possible"] == 60.0 and acme["percent"] == pytest.approx(66.7)
    assert zeta["service_points"] == 5.0
    web = next(s for s in acme["services"] if s["service"] == "website")
    dns = next(s for s in acme["services"] if s["service"] == "dns")
    assert web["state"] == "up" and dns["state"] == "partly" and dns["problem"]

    # Pause stops the clock; end freezes the board.
    assert client.post(_base(world) + "/pause").json()["state"] == "paused" and not checker.running
    assert client.post(_base(world) + "/resume").json()["state"] == "running"
    ended = client.post(_base(world) + "/end").json()
    assert ended["state"] == "ended"
    checker._round("clock")            # after the end: not scored
    assert client.get(_base(world) + "/board").json()["rounds"] == 2


def test_adjustments_need_a_reason_and_change_the_total(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")
    zeta = str(world["zeta"].id)
    assert client.post(_base(world) + "/adjustments", json={"team_id": zeta, "points": 50, "reason": ""}).status_code == 422
    adj = client.post(_base(world) + "/adjustments",
                      json={"team_id": zeta, "points": 50, "reason": "Inject 1: firewall report"}).json()
    board = client.get(_base(world) + "/board").json()
    assert board["teams"][0]["name"] == "Zeta" and board["teams"][0]["adjustments"] == 50.0
    assert client.delete(_base(world) + f"/adjustments/{adj['id']}").status_code == 200
    assert client.get(_base(world) + "/board").json()["teams"][0]["name"] == "Acme"
    # Players can't adjust.
    auth_as(world["alice"])
    assert client.post(_base(world) + "/adjustments",
                       json={"team_id": zeta, "points": -5, "reason": "nope"}).status_code == 403


def test_students_see_their_own_team_and_the_board_until_hidden(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")

    auth_as(world["alice"])
    board = client.get(_base(world) + "/board").json()
    assert all(s["problem"] is None for t in board["teams"] for s in t["services"])   # no reasons for others
    mine = client.get(_base(world) + f"/teams/{world['acme'].id}").json()
    assert mine["team"]["rank"] == 1 and {h["service"] for h in mine["history"]} == {"website", "dns"}
    assert client.get(_base(world) + f"/teams/{world['zeta'].id}").status_code == 403
    my = client.get("/api/me/defense").json()
    assert my[0]["team_name"] == "Acme" and my[0]["rank"] == 1 and my[0]["teams_in_event"] == 2

    auth_as(world["teacher"])
    client.put(_base(world) + "/board", json={"visible": False})
    auth_as(world["alice"])
    assert client.get(_base(world) + "/board").status_code == 403
    assert client.get("/api/me/defense").json()[0]["rank"] is None
    assert client.get(_base(world) + f"/teams/{world['acme'].id}").json()["team"]["rank"] == 0


def test_public_link_works_without_login_and_respects_hiding(client, auth_as, world, db, checker):
    _set_up(client, auth_as, world, db)
    client.post(_base(world) + "/start")
    checker._round("clock")
    key = client.post(_base(world) + "/public-link", json={"on": True}).json()["public_key"]
    assert key

    from app.main import app
    from app.core.security import get_current_user
    app.dependency_overrides.pop(get_current_user, None)
    public = client.get(f"/api/public/scoreboard/{key}").json()
    assert public["visible"] and public["teams"][0]["name"] == "Acme" and public["teams"][0]["team_id"] is None
    assert public["event_id"] is None
    assert client.get("/api/public/scoreboard/not-a-key").status_code == 404

    auth_as(world["teacher"])
    client.put(_base(world) + "/board", json={"visible": False})
    hidden = client.get(f"/api/public/scoreboard/{key}").json()
    assert hidden["visible"] is False and hidden["teams"] == []
    client.post(_base(world) + "/public-link", json={"on": False})
    assert client.get(f"/api/public/scoreboard/{key}").status_code == 404
