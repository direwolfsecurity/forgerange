"""Password guesses are limited, without locking the teacher out."""

import pytest

from app.models.admin_event import AdminEvent
from app.models.enums import RoleType
from app.services import login_guard
from app.services.login_guard import Guesses

from .helpers import PASSWORD, log_in, make_user


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def guesses(clock):
    return Guesses(clock)


def test_waits_grow_and_stop_at_15_minutes(guesses, clock):
    assert [guesses.start("tim", "a") for _ in range(5)] == [0] * 5
    waits = []
    for _ in range(7):
        waits.append(guesses.start("tim", "a"))
        clock.now += waits[-1]
        assert guesses.start("tim", "a") == 0
    assert waits == [60, 120, 240, 480, 900, 900, 900]


def test_another_computer_and_another_login_are_not_held_up(guesses):
    for _ in range(6):
        guesses.start("tim", "student-pc")
    assert guesses.start("tim", "student-pc") > 0
    assert guesses.start("tim", "teacher-pc") == 0
    assert guesses.start("ana", "student-pc") == 0


def test_a_right_password_starts_over(guesses):
    for _ in range(20):
        for _ in range(4):
            assert guesses.start("tim", "a") == 0
        guesses.right("tim", "a")
        if len(guesses.addresses["a"]) > 55:
            break
    assert guesses.start("tim", "a") == 0


def test_one_computer_cannot_try_every_login(guesses, clock):
    assert all(guesses.start(f"user{i}", "a") == 0 for i in range(60))
    assert guesses.start("one-more", "a") > 0
    clock.now += login_guard.ADDRESS_WINDOW + 1
    assert guesses.start("one-more", "a") == 0


def test_a_right_password_without_the_phone_code_is_no_guess_and_no_fresh_start(guesses):
    for _ in range(4):
        guesses.start("tim", "a")
    for _ in range(10):
        assert guesses.start("tim", "a") == 0
        guesses.undo("tim", "a")
    assert guesses.start("tim", "a") == 0
    assert guesses.start("tim", "a") > 0


def test_login_blocks_after_five_wrong_passwords(client, db):
    user = make_user(db, RoleType.super_admin)
    for _ in range(5):
        assert log_in(client, user, "wrong").status_code == 401
    blocked = log_in(client, user)                      # even the right one, until the wait is over
    assert blocked.status_code == 429 and "Wait 1 minute," in blocked.json()["detail"]
    assert blocked.headers["retry-after"] == "60"
    line = db.query(AdminEvent).filter(AdminEvent.kind == "login.blocked", AdminEvent.target == user.username).one()
    assert "wrong passwords" in line.detail


def test_a_username_that_does_not_exist_gets_the_same_answers(client, db):
    before = db.query(AdminEvent).count()
    for _ in range(5):
        r = client.post("/api/login", json={"username": "nobody-here-1", "password": "x"})
        assert r.status_code == 401 and r.json()["detail"] == "Invalid username or password"
    assert client.post("/api/login", json={"username": "nobody-here-1", "password": "x"}).status_code == 429
    assert db.query(AdminEvent).count() == before       # it might be a password typed in the wrong box


def test_changing_your_password_counts_too(client, db):
    user = make_user(db, RoleType.player)
    assert log_in(client, user).status_code == 200
    body = {"current_password": "wrong", "new_password": "another-password"}
    assert [client.put("/api/me/password", json=body).status_code for _ in range(6)] == [400] * 5 + [429]
    assert log_in(client, user, PASSWORD).status_code == 429
