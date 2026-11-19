# Player-facing anchors: the rules around the walk (PROVISIONAL design).

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.services.anchor_play import VERB_CLAIMED

from .play_helpers import author_anchor, build_world, install_fake_lrs, require_skill


def _claim(client, auth_as, user, session_id, value, **extra):
    auth_as(user)
    return client.post(
        f"/api/play/sessions/{session_id}/claims", json={"value": value, **extra}
    )


def _flag_for(client, auth_as, world, session_id):
    auth_as(world.instructor)
    return client.get(f"/api/sessions/{session_id}/flags").json()[0]["flag"]


# --- authoring ------------------------------------------------------------

def test_authoring_refuses_hidden_answer_and_missing_reason(client, auth_as, db):
    world = build_world(db, sessions=False)
    r = author_anchor(client, auth_as, world, key="a", claim_type="answer",
                      visibility="hidden_until_earned", reveal_reason="why",
                      claim_spec={"accepted": ["x"]})
    assert r.status_code == 422 and "hidden" in r.json()["detail"].lower()

    r = author_anchor(client, auth_as, world, key="b", claim_type="flag",
                      visibility="hidden_until_debrief")
    assert r.status_code == 422 and "reveal_reason" in r.json()["detail"]

    r = author_anchor(client, auth_as, world, key="c", claim_type="answer",
                      claim_spec={"mode": "regex", "accepted": [r"(a)\1"]})
    assert r.status_code == 422 and "RE2" in r.json()["detail"]

    r = author_anchor(client, auth_as, world, key="d", claim_type="flag",
                      claim_spec={"accepted": ["x"]})
    assert r.status_code == 422


def test_changing_claim_type_keeps_the_auto_rule_in_step(client, auth_as, db):
    world = build_world(db, sessions=False)
    r = author_anchor(client, auth_as, world, key="k", claim_type="flag")
    anchor_id = r.json()["id"]
    assert [x["match_verb_iri"] for x in r.json()["rules"]] == [VERB_CLAIMED]

    auth_as(world.instructor)
    r = client.patch(f"/api/anchors/{anchor_id}", json={"claim_type": "observed"})
    assert r.status_code == 200, r.text
    assert r.json()["rules"] == []

    r = client.patch(f"/api/anchors/{anchor_id}", json={"claim_type": "answer"})
    assert r.status_code == 422  # an answer needs its spec in the same edit

    r = client.patch(f"/api/anchors/{anchor_id}", json={
        "claim_type": "answer", "claim_spec": {"accepted": ["x"]}})
    assert r.status_code == 200
    assert len(r.json()["rules"]) == 1


def test_a_copy_carries_the_player_facing_fields_and_stays_frozen(
    client, auth_as, db, monkeypatch
):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", claim_type="answer",
                      prompt="Which?", claim_spec={"accepted": ["blue"]})
    anchor_id = r.json()["id"]
    require_skill(db, anchor_id, world.skill.id)

    assert _claim(client, auth_as, world.a_user, world.a_session, "blue",
                  anchor_id=anchor_id).json()["awarded"] is True

    auth_as(world.instructor)
    # Awarded: frozen, including the new columns.
    r = client.patch(f"/api/anchors/{anchor_id}", json={"prompt": "Changed"})
    assert r.status_code == 409

    r = client.post(f"/api/anchors/{anchor_id}/copy")
    assert r.status_code == 201, r.text
    copy = r.json()
    assert copy["version"] == 2
    assert copy["prompt"] == "Which?" and copy["claim_type"] == "answer"
    assert copy["claim_spec"]["accepted"] == ["blue"]
    assert [x["match_verb_iri"] for x in copy["rules"]] == [VERB_CLAIMED]


# --- visibility -----------------------------------------------------------

def test_hidden_flag_is_revealed_by_finding_it(client, auth_as, db, monkeypatch):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="secret", name="Secret",
                      claim_type="flag", visibility="hidden_until_earned",
                      reveal_reason="Real intruders leave quiet files.")
    require_skill(db, r.json()["id"], world.skill.id)

    auth_as(world.a_user)
    assert client.get(f"/api/play/sessions/{world.a_session}/anchors").json() == []

    flag = _flag_for(client, auth_as, world, world.a_session)
    r = _claim(client, auth_as, world.a_user, world.a_session, flag)
    assert r.json()["outcome"] == "accepted" and r.json()["awarded"] is True

    auth_as(world.a_user)
    (shown,) = client.get(f"/api/play/sessions/{world.a_session}/anchors").json()
    assert shown["name"] == "Secret" and shown["status"] == "awarded"
    assert shown["revealed"] is True
    assert shown["reveal_reason"] == "Real intruders leave quiet files."

    # B has not found it: still hidden.
    auth_as(world.b_user)
    assert client.get(f"/api/play/sessions/{world.b_session}/anchors").json() == []


def test_hidden_until_debrief_shows_once_the_session_is_over(client, auth_as, db):
    world = build_world(db)
    author_anchor(client, auth_as, world, key="later", claim_type="observed",
                  visibility="hidden_until_debrief", reveal_reason="Saved for the debrief.")

    auth_as(world.a_user)
    assert client.get(f"/api/play/sessions/{world.a_session}/anchors").json() == []
    r = client.get(f"/api/read/sessions/{world.a_session}/completion")
    assert r.json()["intent"] == []

    db.execute(text("UPDATE forgerange.experience_sessions SET state='stopped' WHERE id=:s"),
               {"s": world.a_session})
    (shown,) = client.get(f"/api/play/sessions/{world.a_session}/anchors").json()
    assert shown["reveal_reason"] == "Saved for the debrief."
    assert client.get(f"/api/read/sessions/{world.a_session}/completion").json()["intent"]


def test_a_hidden_anchor_cannot_be_claimed_by_id(client, auth_as, db, monkeypatch):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="secret", claim_type="flag",
                      visibility="hidden_until_earned", reveal_reason="r")
    r = _claim(client, auth_as, world.a_user, world.a_session, "x", anchor_id=r.json()["id"])
    assert r.status_code == 404


# --- rate limit, running state, failure -------------------------------------

def test_rate_limit_records_every_attempt_but_sends_no_statement(
    client, auth_as, db, monkeypatch
):
    lrs = install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", claim_type="answer",
                      claim_spec={"accepted": ["right"]})
    anchor_id = r.json()["id"]

    for _ in range(10):
        r = _claim(client, auth_as, world.a_user, world.a_session, "wrong", anchor_id=anchor_id)
        assert r.json()["outcome"] == "rejected"
    sent = len(lrs.statements)

    r = _claim(client, auth_as, world.a_user, world.a_session, "right", anchor_id=anchor_id)
    assert r.status_code == 429
    assert len(lrs.statements) == sent

    rows = db.execute(text(
        "SELECT outcome, count(*) FROM forgerange.anchor_claims "
        "WHERE session_id=:s GROUP BY outcome"), {"s": world.a_session}).all()
    assert dict(rows) == {"rejected": 10, "rate_limited": 1}

    auth_as(world.a_user)
    (shown,) = client.get(f"/api/play/sessions/{world.a_session}/anchors").json()
    assert shown["attempts_used"] == 10 and shown["attempts_remaining"] == 0
    history = client.get(f"/api/play/sessions/{world.a_session}/claims").json()
    assert len(history) == 11 and history[-1]["outcome"] == "rate_limited"

    # B has their own allowance.
    r = _claim(client, auth_as, world.b_user, world.b_session, "right", anchor_id=anchor_id)
    assert r.json()["outcome"] == "accepted"


def test_flag_guessing_is_limited_across_the_whole_session(client, auth_as, db, monkeypatch):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    author_anchor(client, auth_as, world, key="f", claim_type="flag")
    for i in range(10):
        assert _claim(client, auth_as, world.a_user, world.a_session,
                      f"FR{{guess{i}}}").json()["outcome"] == "rejected"
    assert _claim(client, auth_as, world.a_user, world.a_session, "FR{again}").status_code == 429


def test_claims_need_a_running_session(client, auth_as, db, monkeypatch):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", claim_type="answer",
                      claim_spec={"accepted": ["x"]})
    db.execute(text("UPDATE forgerange.experience_sessions SET state='stopped' WHERE id=:s"),
               {"s": world.a_session})
    r = _claim(client, auth_as, world.a_user, world.a_session, "x", anchor_id=r.json()["id"])
    assert r.status_code == 409


def test_observed_anchors_take_no_claim(client, auth_as, db):
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="o", claim_type="observed")
    r = _claim(client, auth_as, world.a_user, world.a_session, "x", anchor_id=r.json()["id"])
    assert r.status_code == 422


def test_an_attempt_survives_an_lrs_failure(client, auth_as, db, monkeypatch):
    lrs = install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", claim_type="answer",
                      claim_spec={"accepted": ["right"]})
    anchor_id = r.json()["id"]
    lrs.fail = True
    r = _claim(client, auth_as, world.a_user, world.a_session, "right", anchor_id=anchor_id)
    assert r.status_code == 502
    row = db.execute(text(
        "SELECT outcome, evidence_record_id, emit_error FROM forgerange.anchor_claims "
        "WHERE session_id=:s"), {"s": world.a_session}).one()
    assert row.outcome == "accepted" and row.evidence_record_id is None and row.emit_error

    lrs.fail = False  # retry: the claim is repeated and is not lost or doubled as an award
    r = _claim(client, auth_as, world.a_user, world.a_session, "right", anchor_id=anchor_id)
    assert r.json()["awarded"] is True


# --- who sees what ----------------------------------------------------------

def test_only_staff_see_flags_and_contradiction_detail(client, auth_as, db):
    world = build_world(db)
    author_anchor(client, auth_as, world, key="f", claim_type="flag")
    auth_as(world.b_user)
    assert client.get(f"/api/sessions/{world.a_session}/flags").status_code == 404
    assert client.get(f"/api/sessions/{world.b_session}/flags").status_code == 404  # own session too
    assert client.get(f"/api/anchors/experiences/{world.exp.id}/contradictions").json() == []

    auth_as(world.instructor)
    assert len(client.get(f"/api/sessions/{world.a_session}/flags").json()) == 1


def test_an_instructor_from_another_org_sees_nothing(client, auth_as, db):
    from app.models.enums import RoleType
    from .helpers import make_org, make_real_user

    world = build_world(db)
    author_anchor(client, auth_as, world, key="f", claim_type="flag")
    outsider = make_real_user(db, RoleType.instructor, make_org(db).id)
    auth_as(outsider)
    assert client.get(f"/api/sessions/{world.a_session}/flags").status_code == 404


# --- the database ------------------------------------------------------------

def test_claims_are_append_only(client, auth_as, db, monkeypatch):
    install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", claim_type="answer",
                      claim_spec={"accepted": ["x"]})
    _claim(client, auth_as, world.a_user, world.a_session, "nope", anchor_id=r.json()["id"])

    for sql in (
        "UPDATE forgerange.anchor_claims SET outcome = 'accepted'",
        "UPDATE forgerange.anchor_claims SET value_text = 'edited'",
    ):
        with pytest.raises(DBAPIError):
            with db.begin_nested():
                db.execute(text(sql))

    # The two bookkeeping columns may be set.
    db.execute(text("UPDATE forgerange.anchor_claims SET emit_error = 'e'"))


def test_the_schema_has_no_points_column(db):
    cols = db.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='forgerange' AND table_name IN "
        "('anchors','anchor_claims','session_anchor_flags')")).scalars().all()
    assert not [c for c in cols if "point" in c or "score" in c]


# --- repeat play --------------------------------------------------------------

def test_repeat_play_awards_once_but_records_and_remembers(
    client, auth_as, db, monkeypatch
):
    lrs = install_fake_lrs(monkeypatch)
    world = build_world(db)
    r = author_anchor(client, auth_as, world, key="ans", name="Name it",
                      claim_type="answer", claim_spec={"accepted": ["right"]})
    anchor_id = r.json()["id"]
    require_skill(db, anchor_id, world.skill.id)

    assert _claim(client, auth_as, world.a_user, world.a_session, "right",
                  anchor_id=anchor_id).json()["awarded"] is True

    # The first session ends; a second one starts for the same participant.
    from .helpers import make_running_session
    db.execute(text("UPDATE forgerange.experience_sessions SET state='stopped' WHERE id=:s"),
               {"s": world.a_session})
    second = make_running_session(db, world.exp.id, world.a.id)

    auth_as(world.a_user)
    (shown,) = client.get(f"/api/play/sessions/{second}/anchors").json()
    assert shown["status"] == "previously_earned" and shown["awarded_at"]

    # A wrong answer is still wrong; a correct one is recorded, not re-awarded.
    r = _claim(client, auth_as, world.a_user, second, "wrong", anchor_id=anchor_id)
    assert r.json()["outcome"] == "rejected"
    r = _claim(client, auth_as, world.a_user, second, "right", anchor_id=anchor_id)
    assert r.json()["outcome"] == "already_awarded" and r.json()["awarded"] is False
    assert "already hold" in r.json()["reason"]

    n = db.execute(text("SELECT count(*) FROM forgerange.anchor_awards WHERE participant_id=:p"),
                   {"p": world.a.id}).scalar()
    assert n == 1

    # It appears in this session's history and completion view, and the
    # correct repeat went to the LRS as a `claimed` statement.
    auth_as(world.a_user)
    history = client.get(f"/api/play/sessions/{second}/claims").json()
    assert [h["outcome"] for h in history] == ["rejected", "already_awarded"]
    view = client.get(f"/api/read/sessions/{second}/completion").json()
    (intent,) = view["intent"]
    assert intent["previously_earned"] is True and intent["awarded"] is False
    assert [c["outcome"] for c in view["claims"]] == ["rejected", "already_awarded"]
    assert [s["verb"]["id"] for s in lrs.statements][-1] == VERB_CLAIMED

    # A later anchor version is the same lineage: still once.
    auth_as(world.instructor)
    copy = client.post(f"/api/anchors/{anchor_id}/copy").json()
    auth_as(world.a_user)
    (shown,) = client.get(f"/api/play/sessions/{second}/anchors").json()
    assert shown["anchor_id"] == copy["id"] and shown["status"] == "previously_earned"
    r = _claim(client, auth_as, world.a_user, second, "right", anchor_id=copy["id"])
    assert r.json()["outcome"] == "already_awarded"
    n = db.execute(text("SELECT count(*) FROM forgerange.anchor_awards WHERE participant_id=:p"),
                   {"p": world.a.id}).scalar()
    assert n == 1
