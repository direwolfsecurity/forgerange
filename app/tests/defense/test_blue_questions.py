"""Questions blue teams answer about their own network."""

from decimal import Decimal

import pytest

from app.models.defense import EventDefense, EventFinalTeam
from app.models.event_team import EventTeam
from app.models.objective import EventSubmission
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService
from app.models.team_asset import TeamAsset
from app.services import event_history

from .test_defense import checker, world  # noqa: F401  (fixtures)
from .test_objectives import game  # noqa: F401


@pytest.fixture
def blue(game):  # noqa: F811
    """Acme (alice) and Yaks (yan, yve) are blue, the rest red. Still in set-up."""
    row = game.db.query(EventTeam).filter(EventTeam.event_id == game.event_id,
                                          EventTeam.team_id == game.teams["Yaks"].id).one()
    row.side = "blue"
    game.db.flush()

    def ask(status=201, **extra):
        answer = game.white("post", "/objectives", **{
            "kind": "blue", "question": "Who do you call first?", "points": 5, "answers": ["The help desk"],
            "shown": True, **extra})
        assert answer.status_code == status, answer.text
        return answer.json()

    def state(value):
        game.db.get(EventDefense, game.event_id).state = value
        game.db.flush()

    game.ask, game.state = ask, state
    return game


def test_every_blue_team_earns_full_points_from_set_up(blue):
    q = blue.ask()
    mine = blue.mine("alice", "Acme")
    assert (mine["can_submit"], mine["questions_open"], mine["objectives"]) == (False, True, [])
    assert mine["questions"] == [{"id": q["id"], "question": q["question"], "points": 5, "earned": None,
                                  "answered_by": "", "tries_left": 3}]
    assert blue.result("alice", "Acme", "the  help desk", q["id"]) == ("captured", 5)
    blue.start()
    assert blue.result("yan", "Yaks", "The help desk", q["id"]) == ("captured", 5)
    assert blue.result("yve", "Yaks", "The help desk", q["id"]) == ("again", 0)
    lines = blue.lines()
    assert [(lines[t].questions, lines[t].total) for t in ("Acme", "Yaks")] == [(5, 5), (5, 5)]
    assert blue.mine("yve", "Yaks")["questions"][0]["answered_by"] == blue.people["yan"].username
    assert blue.white("get", "/red").json() == []                # not a red hit


def test_three_different_wrong_answers(blue):
    q = blue.ask()
    tries = [blue.send("alice", "Acme", text, q["id"]).json() for text in ("Bob", " bob ", "Ann")]
    assert [t["tries_left"] for t in tries] == [2, 2, 1]
    assert "didn't cost" in tries[1]["message"] and tries[2]["message"] == "Not right. 1 try left."
    assert blue.send("alice", "Acme", "Eve", q["id"]).json()["message"] == "Not right. No tries left."
    kept = blue.db.query(EventSubmission).count()
    assert blue.send("alice", "Acme", "The help desk", q["id"]).status_code == 409
    assert blue.db.query(EventSubmission).count() == kept
    seen, = blue.white("get", "/objectives").json()
    assert seen["out_of_tries"] == ["Acme"]
    # Another team still has all of its own.
    assert blue.mine("yan", "Yaks")["questions"][0]["tries_left"] == 3


def test_corrected_answers_give_the_tries_back(blue):
    q = blue.ask()
    for text in ("Ann", "Bob", "Eve"):
        blue.send("alice", "Acme", text, q["id"])
    path = f"/objectives/{q['id']}"
    assert blue.white("put", path, answers=["The help desk"]).json()["out_of_tries"] == ["Acme"]    # nothing new
    assert blue.white("put", path, answers=["Ann"]).json()["out_of_tries"] == []
    assert blue.result("alice", "Acme", "Ann", q["id"]) == ("captured", 5)
    assert blue.white("put", path, answers=[]).status_code == 422


def test_each_team_can_have_its_own_answer(blue):
    acme, yaks = str(blue.teams["Acme"].id), str(blue.teams["Yaks"].id)
    q = blue.ask(answers=[], team_answers={acme: ["192.0.2.1"]})
    assert q["unanswerable"] == ["Yaks"]
    assert blue.mine("yan", "Yaks")["questions"] == []            # it has no right answer there
    assert blue.send("yan", "Yaks", "192.0.2.1", q["id"]).status_code == 404
    blue.white("put", f"/objectives/{q['id']}", team_answers={acme: ["192.0.2.1"], yaks: ["192.0.2.2"]})
    assert blue.result("yan", "Yaks", "192.0.2.1", q["id"]) == ("wrong", 0)
    assert blue.result("yan", "Yaks", "192.0.2.2", q["id"]) == ("captured", 5)


def test_red_never_sees_or_answers_them(blue):
    q = blue.ask()
    blue.start(who_submits="any")
    mine = blue.mine("eve", "Zeta")
    assert (mine["questions"], mine["objectives"]) == ([], [])
    assert blue.mine("alice", "Acme")["objectives"] == []
    assert blue.send("eve", "Zeta", "The help desk", q["id"]).status_code == 404


def test_hidden_paused_and_ended(blue):
    q = blue.ask(shown=False)
    assert blue.mine("alice", "Acme")["questions"] == []
    assert blue.send("alice", "Acme", "The help desk", q["id"]).status_code == 404
    blue.white("put", f"/objectives/{q['id']}", shown=True)
    for state in ("paused", "ended"):
        blue.state(state)
        assert blue.send("alice", "Acme", "The help desk", q["id"]).status_code == 409


def test_what_the_white_cell_may_ask(blue):
    acme = str(blue.teams["Acme"].id)
    blue.ask(422, answers=[])
    blue.ask(422, team_id=acme)
    blue.ask(422, team_answers={"00000000-0000-0000-0000-000000000001": ["x"]})
    blue.ask(422, kind="fixed", team_answers={acme: ["x"]})


def test_my_team_page_lists_a_set_up_event_with_questions(blue, client, auth_as):
    blue.white("put", "", round_minutes=15)

    def listed(who):
        auth_as(blue.people[who])
        return [e["state"] for e in client.get("/api/me/defense").json()]

    assert listed("alice") == []
    blue.ask()
    assert listed("alice") == ["setup"]
    assert listed("eve") == []


def test_the_final_scores_keep_them(blue):
    q = blue.start().ask()
    blue.send("alice", "Acme", "The help desk", q["id"])
    event_history.freeze(blue.db, blue.db.get(EventDefense, blue.event_id))
    row = blue.db.query(EventFinalTeam).filter(EventFinalTeam.team_id == blue.teams["Acme"].id).one()
    assert (row.questions, row.total) == (Decimal("5"), Decimal("5"))


def test_the_inventory_suggests_answers(blue):
    db, acme = blue.db, blue.teams["Acme"].id

    def device(name, kind, team=acme, **more):
        row = RangeAsset(name=name, kind=kind, zone="seat", **more)
        db.add(row)
        db.flush()
        db.add(TeamAsset(asset_id=row.id, team_id=team))
        db.flush()
        return row

    device("t-fw", "firewall", mgmt_address="192.0.2.1", seat_network="198.51.100.0/24")
    www = device("t-www", "container", mgmt_address="10.9.9.80", addresses=[{"address": "198.51.100.80"}])
    db.add(AssetService(asset_id=www.id, service="website", address="10.9.9.80", port=80))
    device("t-red-fw", "firewall", team=blue.teams["Zeta"].id, mgmt_address="192.0.2.66")
    db.flush()
    found = {s["question"]: s["team_answers"] for s in blue.white("get", "/suggested-questions").json()}
    assert found == {
        "What is the management address of your firewall?": {str(acme): ["192.0.2.1"]},
        "Which range network belongs to your team? Write it like 192.168.1.0/24.":
            {str(acme): ["198.51.100.0/24", "198.51.100.0", "198.51.100.0 255.255.255.0"]},
        "What is the IP address of your web server?": {str(acme): ["10.9.9.80", "198.51.100.80"]},
    }


def test_players_can_not_read_the_answers(blue, client, auth_as):
    blue.ask()
    auth_as(blue.people["alice"])
    base = f"/api/events/{blue.event_id}/defense"
    assert [client.get(base + p).status_code for p in ("/objectives", "/suggested-questions")] == [403, 403]
    assert "help desk" not in str(blue.mine("alice", "Acme"))
