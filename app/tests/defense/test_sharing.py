"""Who may be passing flags to whom: the clues, and what isn't one."""

from datetime import datetime, timedelta, timezone

from app.models.objective import EventObjective, EventSubmission
from app.services import sharing
from app.services.sharing import Typed

from .test_defense import checker, world  # noqa: F401  (fixtures)
from .test_objectives import game  # noqa: F401  (fixture)

T0 = datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc)


def typed(minute, team, flag="f1", **extra):
    return Typed(at=T0 + timedelta(minutes=minute), team=team, username=team.lower(), address="", flag=flag,
                 objective="o", **extra)


def found(*rows):
    pairs, alone = sharing.find(rows)
    return [(p.teams, [(c.first.team, c.later.team) for c in p.clues]) for p in pairs], [r.team for r in alone]


def test_the_same_flag_minutes_apart_is_a_clue_and_hours_apart_is_not():
    assert found(typed(0, "Yaks"), typed(10, "Xeno")) == ([(("Xeno", "Yaks"), [("Yaks", "Xeno")])], [])
    assert found(typed(0, "Yaks"), typed(11, "Xeno")) == ([], [])


def test_an_old_flag_is_a_clue_however_long_it_took():
    assert found(typed(0, "Yaks"), typed(25, "Xeno", old=True))[0] == [(("Xeno", "Yaks"), [("Yaks", "Xeno")])]


def test_different_flags_and_the_same_team_twice_are_no_clue():
    assert found(typed(0, "Yaks"), typed(1, "Xeno", flag="f2")) == ([], [])
    assert found(typed(0, "Yaks"), typed(1, "Yaks")) == ([], [])


def test_only_a_teams_first_time_with_a_flag_counts():
    # Yaks had it long before; typing it again right before Xeno changes nothing.
    assert found(typed(0, "Yaks"), typed(29, "Yaks"), typed(30, "Xeno")) == ([], [])


def test_pairs_with_more_clues_come_first():
    pairs, _ = found(typed(0, "A"), typed(1, "B"), typed(0, "C", "f2"), typed(1, "D", "f2"),
                     typed(5, "D", "f3"), typed(6, "C", "f3"))
    assert pairs == [(("C", "D"), [("D", "C"), ("C", "D")]), (("A", "B"), [("A", "B")])]


def test_an_expired_flag_nobody_else_typed_is_listed_alone():
    assert found(typed(0, "Yaks", old=True, expired=True)) == ([], ["Yaks"])


def test_the_white_cell_sees_the_clue_and_no_points_change(game):  # noqa: F811
    made = game.start().flag()
    game.result("yan", "Yaks", made["flag"])
    game.result("yve", "Yaks", made["flag"])        # a teammate: normal teamwork
    before = {name: line.total for name, line in game.lines().items()}
    game.result("xia", "Xeno", made["flag"])
    out = game.white("get", "/sharing").json()
    assert [p["teams"] for p in out["pairs"]] == [["Xeno", "Yaks"]]
    clue, = out["pairs"][0]["clues"]
    assert (clue["first_team"], clue["later_team"], clue["box"], clue["owner_name"]) == ("Yaks", "Xeno", "www", "Acme")
    assert clue["old_flag"] is False and clue["same_address"] is True
    after = {name: line.total for name, line in game.lines().items()}
    assert after["Yaks"] == before["Yaks"]


def test_an_old_flag_shows_as_old(game):  # noqa: F811
    made = game.start().flag()
    game.result("yan", "Yaks", made["flag"])
    for row in game.db.query(EventSubmission):
        row.at -= timedelta(minutes=20)
    game.db.flush()
    assert game.white("post", f"/objectives/{made['id']}/new-flag").status_code == 200
    game.db.flush()
    game.result("xia", "Xeno", made["flag"])
    clue, = game.white("get", "/sharing").json()["pairs"][0]["clues"]
    assert clue["old_flag"] is True


def test_questions_wrong_answers_and_own_boxes_are_left_out(game):  # noqa: F811
    game.start(who_submits="any")
    made = game.flag()
    q = game.flag(kind="fixed", question="Which web server?", answers=["apache"], shown=True)
    game.result("yan", "Yaks", "apache", q["id"])
    game.result("xia", "Xeno", "apache", q["id"])
    game.result("yan", "Yaks", "DW{nope}")
    game.result("xia", "Xeno", "DW{nope}")
    game.result("alice", "Acme", made["flag"])
    game.result("xia", "Xeno", made["flag"])
    assert game.white("get", "/sharing").json() == {"close_minutes": 10, "pairs": [], "stale": []}


def test_players_cannot_read_it(game, client, auth_as):  # noqa: F811
    game.start().flag()
    auth_as(game.people["yan"])
    assert client.get(f"/api/events/{game.event_id}/defense/sharing").status_code == 403


def test_a_deleted_objective_leaves_no_broken_clue(game):  # noqa: F811
    made = game.start().flag()
    game.result("yan", "Yaks", made["flag"])
    game.result("xia", "Xeno", made["flag"])
    game.db.query(EventObjective).filter(EventObjective.id == made["id"]).delete()
    game.db.expire_all()
    assert game.white("get", "/sharing").json()["pairs"] == []
