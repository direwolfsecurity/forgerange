"""Phone codes (2FA): optional, for teacher and admin accounts only."""

import pytest

from app.models.enums import RoleType
from app.models.user_phone_code import UserPhoneCode
from app.services import phone_codes

from .helpers import PASSWORD, log_in, make_user

URL = "/api/me/phone-code"


@pytest.fixture
def step(monkeypatch):
    """The clock, in 30-second steps. Move it with step.now += 1."""
    class Step:
        now = 50_000_000
    monkeypatch.setattr(phone_codes, "_step_now", lambda: Step.now)
    return Step


def turn_on(client, db, step, role=RoleType.instructor):
    user = make_user(db, role)
    assert log_in(client, user).status_code == 200
    begun = client.post(f"{URL}/start", json={"password": PASSWORD})
    assert begun.status_code == 200, begun.text
    secret = begun.json()["secret"]
    done = client.post(f"{URL}/confirm", json={"code": phone_codes.code_at(secret, step.now)})
    assert done.status_code == 200, done.text
    step.now += 1
    return user, secret, done.json()["recovery_codes"]


def test_the_codes_match_the_standard():
    """RFC 6238's own SHA-1 examples (last 6 digits)."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for at, code in ((59, "287082"), (1111111109, "081804"), (2000000000, "279037")):
        assert phone_codes.code_at(secret, at // 30) == code


@pytest.mark.parametrize("role", [RoleType.instructor, RoleType.super_admin])
def test_nobody_is_asked_unless_they_turned_it_on(client, db, role):
    user = make_user(db, role)
    assert log_in(client, user).status_code == 200
    assert client.get(URL).json() == {"allowed": True, "on": False, "recovery_left": 0}


def test_players_do_not_have_it(client, db):
    user = make_user(db, RoleType.player)
    log_in(client, user)
    assert client.get(URL).json()["allowed"] is False
    assert client.post(f"{URL}/start", json={"password": PASSWORD}).status_code == 403


def test_turning_it_on_and_logging_in_with_it(client, db, step):
    user, secret, recovery = turn_on(client, db, step)
    row = db.get(UserPhoneCode, user.id)
    assert secret not in row.secret_encrypted and len(recovery) == 8
    assert not any(c.replace("-", "") in row.recovery_hashes for c in recovery)

    client.cookies.clear()
    asked = log_in(client, user)
    assert asked.status_code == 403 and "code from your phone" in asked.json()["detail"]
    assert "session" not in client.cookies
    assert log_in(client, user, code="000000").status_code == 403
    code = phone_codes.code_at(secret, step.now)
    assert log_in(client, user, code=f"{code[:3]} {code[3:]}").status_code == 200
    assert log_in(client, user, code=code).status_code == 403                # used
    assert log_in(client, user, "wrong", code=code).status_code == 401


def test_starting_without_finishing_changes_nothing(client, db, step):
    user = make_user(db, RoleType.instructor)
    log_in(client, user)
    begun = client.post(f"{URL}/start", json={"password": PASSWORD}).json()
    assert begun["picture"].startswith("data:image/svg+xml")
    assert client.post(f"{URL}/confirm", json={"code": "000000"}).status_code == 400
    assert log_in(client, user).status_code == 200


def test_the_clock_may_be_one_step_off(client, db, step):
    user, secret, _ = turn_on(client, db, step)
    step.now += 10
    assert log_in(client, user, code=phone_codes.code_at(secret, step.now - 2)).status_code == 403
    assert log_in(client, user, code=phone_codes.code_at(secret, step.now + 1)).status_code == 200


def test_a_recovery_code_works_once(client, db, step):
    user, _, recovery = turn_on(client, db, step)
    assert log_in(client, user, code=recovery[0].upper()).status_code == 200
    assert client.get(URL).json()["recovery_left"] == 7
    assert log_in(client, user, code=recovery[0]).status_code == 403


def test_guessing_codes_is_limited(client, db, step):
    user, secret, _ = turn_on(client, db, step)
    for _ in range(5):
        assert log_in(client, user, code="000000").status_code == 403
        log_in(client, user)                            # asking again gives no fresh tries
    assert log_in(client, user, code=phone_codes.code_at(secret, step.now)).status_code == 429


def test_turning_it_off_needs_the_password_and_a_code(client, db, step):
    user, secret, _ = turn_on(client, db, step)
    code = phone_codes.code_at(secret, step.now)
    assert client.post(f"{URL}/start", json={"password": PASSWORD}).status_code == 409
    assert client.post(f"{URL}/off", json={"password": PASSWORD}).status_code == 403
    assert client.post(f"{URL}/off", json={"password": "wrong", "code": code}).status_code == 400
    assert client.post(f"{URL}/off", json={"password": PASSWORD, "code": code}).status_code == 204
    assert log_in(client, user).status_code == 200
