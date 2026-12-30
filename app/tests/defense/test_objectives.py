"""Event objectives: flags and questions, who gets what, what blue loses, and the log."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.models.defense import EventDefense, EventRedFinding
from app.models.enums import RoleType
from app.models.event_team import EventTeam
from app.models.objective import EventObjectiveFlag, EventSubmission
from app.services import defense as score, objectives as svc

from ..paths.helpers import make_team, make_user
from .test_defense import _base, _running, checker, world  # noqa: F401  (fixtures)

T0 = datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc)


# ------------------------------------------------------------ what blue loses (pure)

def hit(minute, points, blue=None, objective=None, round=None):
    return SimpleNamespace(happened_at=T0 + timedelta(minutes=minute), points=Decimal(points),
                           blue_points=None if blue is None else Decimal(blue), objective_id=objective, round=round)


ROUNDS = {6: (T0 + timedelta(minutes=15), Decimal("40")), 7: (T0 + timedelta(minutes=30), Decimal("40"))}


def losses(hits, rounds=ROUNDS, cap="50"):
    taken, spared = score.blue_losses(hits, rounds, None if cap is None else Decimal(cap))
    return float(taken), float(spared)


def test_an_objective_costs_its_owner_once_and_at_full_value():
    assert losses([hit(1, 15, blue=15, objective="a"), hit(2, 11, blue=15, objective="a")]) == (15, 0)


def test_the_limit_is_per_round_and_counts_every_kind_of_hit():
    same_round = [hit(1, 15, round=6), hit(5, 25)]
    assert losses(same_round) == (20, 20)
    assert losses([hit(1, 15, round=6), hit(20, 25)]) == (35, 5)
    assert losses(same_round, cap=None) == (40, 0)
    assert losses(same_round, cap="0") == (0, 40)


def test_hits_after_the_last_round_share_one_more():
    assert losses([hit(31, 15), hit(40, 15)]) == (20, 10)


def test_no_limit_before_the_first_round():
    assert losses([hit(1, 90)], rounds={}) == (90, 0)


# ------------------------------------------------------------ an event with three red teams

@pytest.fixture
def game(client, auth_as, world, db, checker):  # noqa: F811
    """Running. Acme is blue; Zeta (eve), Yaks (yan, yve) and Xeno (xia) and Wolf (wes) are red."""
    people = {"eve": world["eve"], "alice": world["alice"]}
    teams = {"Acme": world["acme"], "Zeta": world["zeta"]}
    for team, names in (("Yaks", ("yan", "yve")), ("Xeno", ("xia",)), ("Wolf", ("wes",))):
        for name in names:
            people[name] = make_user(db, RoleType.player, world["org"])
        teams[team] = make_team(db, world["org"], *[people[n] for n in names], name=team)
        db.add(EventTeam(event_id=world["event"].id, team_id=teams[team].id))
    db.flush()
    for row in db.query(EventTeam).filter(EventTeam.event_id == world["event"].id):
        row.side = "blue" if row.team_id == world["acme"].id else "red"
    db.flush()
    base = _base(world)

    class Game:
        def start(self, **rules):
            _running(client, auth_as, world, db)
            row = db.get(EventDefense, world["event"].id)
            for key, value in rules.items():
                setattr(row, key, value)
            db.flush()
            return self

        def white(self, method, path, **body):
            auth_as(world["teacher"])
            kwargs = {"json": body} if method in ("post", "put") else {}
            return getattr(client, method)(base + path, **kwargs)

        def flag(self, **extra):
            body = {"kind": "flag", "question": "Root flag", "team_id": str(teams["Acme"].id), "box": "www",
                    "points": 50, **extra}
            answer = self.white("post", "/objectives", **body)
            assert answer.status_code == 201, answer.text
            return answer.json()

        def send(self, who, team, text, objective=None):
            auth_as(people[who])
            return client.post(base + "/submit", json={"team_id": str(teams[team].id), "answer": text,
                                                       "objective_id": objective})

        def result(self, *args, **kwargs):
            answer = self.send(*args, **kwargs)
            assert answer.status_code == 200, answer.text
            return answer.json()["outcome"], answer.json()["points"]

        def mine(self, who, team):
            auth_as(people[who])
            return client.get(base + f"/my-objectives/{teams[team].id}").json()

        def lines(self):
            db.expire_all()
            return {t.name: t for t in score.tally(db, world["event"].id)[0]}

    g = Game()
    g.people, g.teams, g.db, g.event_id = people, teams, db, world["event"].id
    return g


def test_first_teams_get_100_75_50_then_it_is_only_logged(game):
    flag = game.start().flag()["flag"]
    assert flag.startswith("DW{") and len(flag) == 20
    assert game.result("eve", "Zeta", f"  {flag} ") == ("captured", 50)
    assert game.result("yan", "Yaks", flag) == ("captured", 37.5)
    assert game.result("yve", "Yaks", flag) == ("again", 0)
    assert game.result("xia", "Xeno", flag) == ("captured", 25)
    assert game.result("wes", "Wolf", flag) == ("logged", 0)
    assert game.result("wes", "Wolf", flag) == ("again", 0)
    lines = game.lines()
    assert [float(lines[t].total) for t in ("Zeta", "Yaks", "Xeno", "Wolf")] == [50, 37.5, 25, 0]
    assert game.white("get", "/objectives").json()[0]["captured_by"] == ["Zeta", "Yaks", "Xeno", "Wolf"]


def test_blue_loses_an_objective_once_and_never_goes_below_zero(game):
    flag = game.start().flag()["flag"]
    game.send("eve", "Zeta", flag)
    game.send("yan", "Yaks", flag)
    acme = game.lines()["Acme"]
    assert acme.red == Decimal("50") and acme.total == 0
    assert game.white("put", "", floor_at_zero=False).status_code == 200
    assert game.lines()["Acme"].total == Decimal("-50")


def test_dismissing_the_first_capture_leaves_the_loss_with_the_next(game):
    flag = game.start().flag()["flag"]
    game.send("eve", "Zeta", flag)
    first = game.white("get", "/red").json()[0]
    assert first["source"] == "capture" and first["red_team_name"] == "Zeta"
    game.white("put", f"/red/{first['id']}", status="dismissed")
    assert game.lines()["Acme"].red == 0
    game.send("yan", "Yaks", flag)
    lines = game.lines()
    assert lines["Acme"].red == Decimal("50") and lines["Yaks"].total == Decimal("37.50") and lines["Zeta"].total == 0


def test_nobodys_box_costs_no_blue_team(game):
    flag = game.start().flag(team_id=None)["flag"]
    assert game.result("eve", "Zeta", flag) == ("captured", 50)
    assert game.lines()["Acme"].red == 0


def test_a_new_flag_keeps_the_old_one_good_for_a_round_and_the_places(game):
    made = game.start().flag()
    game.send("eve", "Zeta", made["flag"])
    new = game.white("post", f"/objectives/{made['id']}/new-flag").json()["flag"]
    assert new != made["flag"]
    assert game.result("eve", "Zeta", new) == ("again", 0)
    assert game.result("yan", "Yaks", made["flag"]) == ("captured", 37.5)     # the old one, just in time
    old = game.db.query(EventObjectiveFlag).filter(EventObjectiveFlag.value == made["flag"]).one()
    assert timedelta(minutes=4) < old.good_until - datetime.now(timezone.utc) <= timedelta(minutes=5)
    old.good_until = datetime.now(timezone.utc)
    game.db.flush()
    assert game.result("xia", "Xeno", made["flag"]) == ("expired", 0)
    assert game.result("xia", "Xeno", new) == ("captured", 25)


def test_a_pause_does_not_use_up_the_old_flag(game):
    made = game.start().flag()
    game.white("post", f"/objectives/{made['id']}/new-flag")
    old = game.db.query(EventObjectiveFlag).filter(EventObjectiveFlag.value == made["flag"]).one()
    until = old.good_until
    assert game.white("post", "/pause").status_code == 200
    assert game.send("eve", "Zeta", made["flag"]).status_code == 409
    row = game.db.get(EventDefense, game.event_id)
    row.paused_at -= timedelta(hours=18)      # as if it had been paused overnight
    old.good_until = until - timedelta(hours=18)
    game.db.flush()
    assert game.white("post", "/resume").status_code == 200
    game.db.refresh(old)
    assert abs(old.good_until - until) < timedelta(seconds=30)
    assert game.result("eve", "Zeta", made["flag"])[0] == "captured"


def test_once_per_player_keeps_the_teams_place(game):
    flag = game.start(capture_by="player").flag()["flag"]
    assert game.result("yan", "Yaks", flag) == ("captured", 50)
    assert game.result("eve", "Zeta", flag) == ("captured", 37.5)
    assert game.result("yve", "Yaks", flag) == ("captured", 50)
    assert game.result("yve", "Yaks", flag) == ("again", 0)


def test_other_rules_flat_percent_and_paying_again(game):
    made = game.start(tier_percents=[100], tier_after_percent=Decimal("20"), repeat_pays=True).flag()
    assert game.result("eve", "Zeta", made["flag"]) == ("captured", 50)
    assert game.result("yan", "Yaks", made["flag"]) == ("captured", 10)
    assert game.result("eve", "Zeta", made["flag"]) == ("again", 0)
    new = game.white("post", f"/objectives/{made['id']}/new-flag").json()["flag"]
    assert game.result("yan", "Yaks", new) == ("captured", 10)        # still second
    assert game.result("eve", "Zeta", new) == ("captured", 50)
    assert game.lines()["Acme"].red == Decimal("50")                  # blue still loses it once


def test_only_red_submits_unless_the_event_says_any_team(game):
    game.start()
    other = game.flag(team_id=str(game.teams["Zeta"].id), box="kali")["flag"]
    own = game.flag()["flag"]
    assert game.send("alice", "Acme", other).status_code == 403
    game.db.get(EventDefense, game.event_id).who_submits = "any"
    game.db.flush()
    assert game.result("alice", "Acme", own) == ("own", 0)
    assert game.result("alice", "Acme", other) == ("captured", 50)
    assert game.lines()["Acme"].total == Decimal("50")


def test_a_question_with_a_fixed_answer(game):
    game.start()
    made = game.white("post", "/objectives", kind="fixed", question="What web server is it?", points=5,
                      team_id=str(game.teams["Acme"].id), answers=["Apache 2.4.58", "2.4.58"], shown=False).json()
    assert game.send("eve", "Zeta", "2.4.58", made["id"]).status_code == 404     # not shown yet
    assert game.mine("eve", "Zeta")["objectives"] == []
    game.white("put", f"/objectives/{made['id']}", shown=True)
    seen = game.mine("eve", "Zeta")["objectives"][0]
    assert seen["question"] == "What web server is it?" and "answers" not in seen
    assert game.result("eve", "Zeta", "2.4.57", made["id"]) == ("wrong", 0)
    assert game.result("eve", "Zeta", "2.4.58") == ("wrong", 0)                  # no question given
    assert game.result("eve", "Zeta", "apache  2.4.58", made["id"]) == ("captured", 5)
    seen = game.mine("eve", "Zeta")["objectives"][0]
    assert seen["captured"] is True and seen["earned"] == 5
    # Reading a banner earns red its points and costs blue nothing.
    assert (game.lines()["Zeta"].total, game.lines()["Acme"].red) == (Decimal("5"), Decimal("0"))


def test_players_never_see_hidden_flags_or_their_own_boxes(game):
    made = game.start().flag()
    game.flag(team_id=str(game.teams["Zeta"].id), shown=True)
    assert game.mine("eve", "Zeta")["objectives"] == []
    game.send("eve", "Zeta", made["flag"])
    mine = game.mine("eve", "Zeta")
    assert [o["id"] for o in mine["objectives"]] == [made["id"]]
    assert "DW{" not in str(mine)
    assert game.mine("alice", "Acme")["can_submit"] is False


def test_everything_typed_is_logged_with_who_and_what_it_was(game):
    made = game.start().flag()
    game.white("post", f"/objectives/{made['id']}/new-flag")
    game.send("eve", "Zeta", "DW{guess}")
    game.send("eve", "Zeta", made["flag"])
    log = game.white("get", "/submissions").json()
    assert [r["outcome"] for r in log] == ["captured", "wrong"]
    assert log[0]["username"] == game.people["eve"].username and log[0]["team_name"] == "Zeta"
    assert log[0]["owner_name"] == "Acme" and log[0]["box"] == "www" and log[0]["old_flag"] is True
    assert log[1]["typed"] == "DW{guess}" and log[0]["address"]


def test_ten_tries_a_minute(game):
    game.start()
    for n in range(svc.TRIES_PER_MINUTE):
        assert game.result("eve", "Zeta", f"guess {n}")[0] == "wrong"
    assert game.send("eve", "Zeta", "one more").status_code == 429
    assert game.result("yan", "Yaks", "another player")[0] == "wrong"
    for row in game.db.query(EventSubmission):
        row.at -= timedelta(minutes=2)
    game.db.flush()
    assert game.result("eve", "Zeta", "later")[0] == "wrong"


def test_who_may_do_what(game):
    made = game.start().flag()
    assert game.send("eve", "Yaks", made["flag"]).status_code == 403            # not on that team
    auth = {"get": ["/objectives", "/submissions"], "post": [f"/objectives/{made['id']}/new-flag"]}
    game.send("eve", "Zeta", "x")     # now signed in as a player
    from app.core.security import get_current_user
    from app.main import app
    from fastapi.testclient import TestClient
    player = TestClient(app)
    assert app.dependency_overrides[get_current_user]().id == game.people["eve"].id
    for method, paths in auth.items():
        for path in paths:
            assert getattr(player, method)(f"/api/events/{game.event_id}/defense{path}").status_code == 403


def test_an_answered_objective_cannot_be_deleted(game):
    made, unused = game.start().flag(), game.flag(box="mail")
    game.send("eve", "Zeta", made["flag"])
    assert game.white("delete", f"/objectives/{made['id']}").status_code == 409
    assert game.white("delete", f"/objectives/{unused['id']}").status_code == 200


def test_rules_lock_at_the_start_but_limits_can_be_tuned(game):
    before = game.white("get", "").json()
    assert before["tier_percents"] == [100, 75, 50] and before["red_cap_percent"] == 50 and before["floor_at_zero"]
    changed = game.white("put", "", tier_percents=[100, 100], who_submits="any", red_cap_percent=None).json()
    assert changed["tier_percents"] == [100, 100] and changed["red_cap_percent"] is None
    assert game.white("put", "", red_points=30).json()["red_cap_percent"] is None      # not sent: not changed
    game.start()
    assert game.white("put", "", tier_percents=[100]).status_code == 409
    assert game.white("put", "", red_cap_percent=25).json()["red_cap_percent"] == 25
    assert game.white("put", "", tier_percents=[101]).status_code == 422


def test_the_limit_reaches_the_board(game, checker):  # noqa: F811
    flag = game.start().flag()["flag"]
    game.send("eve", "Zeta", flag)
    checker._round("clock")
    acme = next(t for t in game.white("get", "/board").json()["teams"] if t["name"] == "Acme")
    # Acme could earn 30 this round (website 10, dns 20), so red takes at most 15.
    assert acme["red"] == 15 and acme["red_spared"] == 35
    assert game.db.query(EventRedFinding).filter(EventRedFinding.source == "capture").one().points == Decimal("50")
