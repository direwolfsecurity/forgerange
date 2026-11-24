# The framing a session runs at is recorded when the session starts, frozen onto
# every award it produces, and read by the skill evaluator. Needs migration 013.

import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.anchor_award import AnchorAward
from app.models.enums import RoleType
from app.models.evidence_record import EvidenceRecord
from app.routes import sessions as sessions_route
from app.services.anchor_awarder import award_anchors_for_evidence
from app.services.skill_evaluator import evaluate_anchor_award_in, rebuild_participant_skills_in

from runtime.repositories.session_repository import SessionRepository

from .helpers import (
    make_anchor,
    make_anchor_context_requirement,
    make_anchor_rule,
    make_experience,
    make_org,
    make_participant,
    make_real_user,
    make_skill,
    make_skill_rule,
    make_user_participant,
)

PROFILE = {"profile": "network_service_identification"}


class UowOverTestDb:
    """RuntimeUnitOfWork opens its own committing connection; this runs the same
    repository calls inside the test's rolled-back transaction instead."""

    def __init__(self, db):
        self.db, self.sessions = db, SessionRepository(db)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def commit(self):
        self.db.flush()

    def rollback(self):
        pass


@pytest.fixture
def play(monkeypatch, db, auth_as):
    monkeypatch.setattr(sessions_route, "RuntimeUnitOfWork", lambda: UowOverTestDb(db))
    monkeypatch.setattr(sessions_route, "ensure_session_flags", lambda *a, **k: None)


def _setup(db, auth_as, *, metadata=PROFILE):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    exp.metadata_json = dict(metadata)
    db.flush()
    user = make_real_user(db, RoleType.player, org.id)
    participant = make_user_participant(db, user)
    auth_as(user)
    return exp, participant, user


def _session_row(db, session_id):
    return db.execute(
        text("SELECT * FROM forgerange.experience_sessions WHERE id = :s"), {"s": session_id}
    ).mappings().one()


def _start(client, exp, **body):
    return client.post("/api/sessions/", json={"experience_id": str(exp.id), **body})


# --- recording at session start -------------------------------------------------------------------

def test_the_chosen_framing_is_recorded_on_the_session(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    r = _start(client, exp, perspective="offensive", level="advanced_beginner")
    assert r.status_code == 201, r.text

    row = _session_row(db, r.json()["session_id"])
    assert (row["dreyfus_level"], row["instruction_level"], row["environment_level"]) == ("advanced_beginner", 2, 2)
    assert (row["perspective"], row["framing_source"], row["framing_assigned_by"]) == ("offensive", "chosen", None)
    assert row["framing_hash"] and row["framing"]["level"] == "advanced_beginner"
    assert row["framing"]["transforms"], "the deployed transforms are stored, not just the label"


def test_no_choice_defaults_to_offensive_novice(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    row = _session_row(db, _start(client, exp).json()["session_id"])
    assert (row["dreyfus_level"], row["perspective"]) == ("novice", "offensive")


def test_an_experience_without_a_profile_records_no_framing(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as, metadata={})
    r = _start(client, exp)
    assert r.status_code == 201, r.text
    row = _session_row(db, r.json()["session_id"])
    assert row["dreyfus_level"] is None and row["framing"] is None and row["perspective"] is None


def test_an_unsupported_perspective_or_level_is_a_422(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    assert _start(client, exp, perspective="defensive").status_code == 422
    assert _start(client, exp, level="legendary").status_code == 422


def test_a_choice_on_an_experience_with_no_profile_is_refused(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as, metadata={})
    assert _start(client, exp, level="expert").status_code == 422


def test_an_instructor_assignment_wins_and_is_recorded(client, db, auth_as, play):
    exp, participant, user = _setup(db, auth_as)
    teacher = make_real_user(db, RoleType.instructor, exp.org_id)
    db.execute(
        text("INSERT INTO forgerange.experience_participants"
             " (experience_id, participant_id, assigned_level, assigned_by, assigned_at)"
             " VALUES (:e, :p, 'advanced_beginner', :t, now())"),
        {"e": exp.id, "p": participant.id, "t": teacher.id},
    )
    r = _start(client, exp)
    assert r.status_code == 201, r.text
    row = _session_row(db, r.json()["session_id"])
    assert (row["dreyfus_level"], row["framing_source"]) == ("advanced_beginner", "assigned")
    assert row["framing_assigned_by"] == teacher.id


def test_a_player_cannot_override_the_assignment(client, db, auth_as, play):
    exp, participant, _ = _setup(db, auth_as)
    teacher = make_real_user(db, RoleType.instructor, exp.org_id)
    db.execute(
        text("INSERT INTO forgerange.experience_participants"
             " (experience_id, participant_id, assigned_level, assigned_by, assigned_at)"
             " VALUES (:e, :p, 'advanced_beginner', :t, now())"),
        {"e": exp.id, "p": participant.id, "t": teacher.id},
    )
    assert _start(client, exp, level="novice").status_code == 409


def test_the_recorded_framing_cannot_be_changed_but_the_state_can(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    sid = _start(client, exp, level="advanced_beginner").json()["session_id"]

    db.execute(text("UPDATE forgerange.experience_sessions SET state = 'starting' WHERE id = :s"), {"s": sid})
    with pytest.raises(DBAPIError):
        with db.begin_nested():
            db.execute(
                text("UPDATE forgerange.experience_sessions SET dreyfus_level = 'expert' WHERE id = :s"),
                {"s": sid},
            )


# --- freezing onto awards -------------------------------------------------------------------------

def _framed_session(db, exp, participant, level="competent", i=3, e=3, started_ago_s=3600, ended=False):
    now = datetime.now(timezone.utc)
    return db.execute(
        text("INSERT INTO forgerange.experience_sessions"
             " (experience_id, participant_id, state, started_at, ended_at, dreyfus_level,"
             "  instruction_level, environment_level, perspective, framing_source, framing, framing_hash)"
             " VALUES (:e, :p, :st, :sa, :ea, :lvl, :i, :en, 'offensive', 'chosen',"
             "  CAST(:f AS jsonb), 'h') RETURNING id"),
        {"e": exp.id, "p": participant.id, "st": "stopped" if ended else "running",
         "sa": now - timedelta(seconds=started_ago_s), "ea": now - timedelta(seconds=60) if ended else None,
         "lvl": level, "i": i, "en": e, "f": '{"level": "%s"}' % level},
    ).scalar_one()


def _evidence(db, exp, participant, at=None):
    now = at or datetime.now(timezone.utc)
    rec = EvidenceRecord(
        participant_id=participant.id, experience_id=exp.id, lrs_statement_id=uuid4(),
        verb_iri="urn:verb:x", object_iri="urn:obj:x", statement_timestamp=now,
        lrs_stored_at=now, received_at=now, raw_statement={}, created_at=now,
    )
    db.add(rec)
    db.flush()
    return rec


def _anchored(db, exp):
    anchor = make_anchor(db, exp.id)
    make_anchor_rule(db, anchor.id, match_verb_iri="urn:verb:x")
    return anchor


def test_an_award_freezes_the_framing_of_the_session_it_came_from(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor = _anchored(db, exp)
    sid = _framed_session(db, exp, participant)

    award_anchors_for_evidence(db=db, evidence=_evidence(db, exp, participant))

    award = db.query(AnchorAward).filter_by(anchor_id=anchor.id).one()
    assert award.context_json["level"] == "competent"
    assert award.context_json["session_id"] == str(sid)
    assert (award.context_json["instruction_level"], award.context_json["environment_level"]) == (3, 3)


def test_evidence_from_a_later_session_is_not_credited_to_an_earlier_framing(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor = _anchored(db, exp)
    _framed_session(db, exp, participant, level="expert", i=5, e=5, started_ago_s=7200, ended=True)
    _framed_session(db, exp, participant, level="novice", i=1, e=1, started_ago_s=600)

    award_anchors_for_evidence(db=db, evidence=_evidence(db, exp, participant))

    award = db.query(AnchorAward).filter_by(anchor_id=anchor.id).one()
    assert award.context_json["level"] == "novice"


def test_an_award_with_no_framed_session_has_no_context(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor = _anchored(db, exp)
    award_anchors_for_evidence(db=db, evidence=_evidence(db, exp, participant))
    assert db.query(AnchorAward).filter_by(anchor_id=anchor.id).one().context_json is None


# --- the evaluator reads the frozen framing ------------------------------------------------------------------

def _levels_asserted(db, participant, skill):
    return {r for r in db.execute(
        text("SELECT dreyfus_level FROM forgerange.skill_assertions"
             " WHERE participant_id = :p AND skill_id = :s"),
        {"p": participant.id, "s": skill.id}).scalars()}


def _skilled_anchor(db, exp):
    anchor = make_anchor(db, exp.id)
    skill = make_skill(db)
    for lvl in ("novice", "competent", "expert"):
        make_skill_rule(db, skill.id, {}, level=lvl)
        make_anchor_context_requirement(db, anchor.id, skill.id, lvl)
    return anchor, skill


def _award_with(db, anchor, participant, context):
    award = AnchorAward(anchor_id=anchor.id, participant_id=participant.id, context_json=context)
    db.add(award)
    db.flush()
    return award


def test_playing_at_competent_earns_novice_and_competent_but_not_expert(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor, skill = _skilled_anchor(db, exp)
    award = _award_with(db, anchor, participant, {"level": "competent"})

    evaluate_anchor_award_in(db, award.id)

    assert _levels_asserted(db, participant, skill) == {"novice", "competent"}


def test_an_award_with_no_framing_still_earns_novice_only(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor, skill = _skilled_anchor(db, exp)
    award = _award_with(db, anchor, participant, None)

    evaluate_anchor_award_in(db, award.id)

    assert _levels_asserted(db, participant, skill) == {"novice"}


def test_a_rebuild_replays_each_award_with_its_own_frozen_framing(db):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor, skill = _skilled_anchor(db, exp)
    _award_with(db, anchor, participant, {"level": "expert"})

    rebuild_participant_skills_in(db, participant.id)

    assert _levels_asserted(db, participant, skill) == {"novice", "competent", "expert"}


# --- the instructor assigns a perspective / level --------------------------------------------------------

def _enrolment(db, exp, participant):
    return db.execute(
        text("INSERT INTO forgerange.experience_participants (experience_id, participant_id)"
             " VALUES (:e, :p) RETURNING id"),
        {"e": exp.id, "p": participant.id},
    ).scalar_one()


def _teacher_and_enrolment(db, auth_as, metadata=PROFILE):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id, lifecycle_state="operational")
    exp.metadata_json = dict(metadata)
    db.flush()
    participant = make_participant(db, org_id=org.id)
    teacher = make_real_user(db, RoleType.instructor, org.id)
    auth_as(teacher)
    return teacher, exp, _enrolment(db, exp, participant)


def _put(client, enrolment, **body):
    return client.put(f"/api/experience-participants/{enrolment}", json=body)


def test_an_instructor_can_assign_a_level_and_it_records_who(client, db, auth_as):
    teacher, _, eid = _teacher_and_enrolment(db, auth_as)
    r = _put(client, eid, assigned_level="advanced_beginner", assigned_perspective="offensive")
    assert r.status_code == 200, r.text
    assert (r.json()["assigned_level"], r.json()["assigned_perspective"]) == ("advanced_beginner", "offensive")
    row = db.execute(
        text("SELECT assigned_by, assigned_at FROM forgerange.experience_participants WHERE id = :i"),
        {"i": eid},
    ).one()
    assert row.assigned_by == teacher.id and row.assigned_at is not None


def test_assigning_something_the_experience_does_not_offer_is_422(client, db, auth_as):
    _, _, eid = _teacher_and_enrolment(db, auth_as)
    assert _put(client, eid, assigned_level="legendary").status_code == 422
    assert _put(client, eid, assigned_perspective="defensive").status_code == 422  # no driver yet
    assert _put(client, eid, assigned_perspective="sideways").status_code == 422


def test_nothing_can_be_assigned_on_an_experience_with_no_profile(client, db, auth_as):
    _, _, eid = _teacher_and_enrolment(db, auth_as, metadata={})
    assert _put(client, eid, assigned_level="expert").status_code == 422  # not buildable yet


def test_clearing_the_assignment_clears_who_set_it(client, db, auth_as):
    _, _, eid = _teacher_and_enrolment(db, auth_as)
    _put(client, eid, assigned_level="advanced_beginner")
    r = _put(client, eid, assigned_level=None)
    assert r.status_code == 200 and r.json()["assigned_level"] is None
    row = db.execute(
        text("SELECT assigned_by, assigned_at FROM forgerange.experience_participants WHERE id = :i"),
        {"i": eid},
    ).one()
    assert row.assigned_by is None and row.assigned_at is None


def test_an_unrelated_update_leaves_the_assignment_alone(client, db, auth_as):
    teacher, _, eid = _teacher_and_enrolment(db, auth_as)
    _put(client, eid, assigned_level="advanced_beginner")
    assert _put(client, eid, role="player").status_code == 200
    assert db.execute(
        text("SELECT assigned_by FROM forgerange.experience_participants WHERE id = :i"), {"i": eid}
    ).scalar_one() == teacher.id


# --- the evidence names its session ---------------------------------------------------------------------------------

def test_an_award_uses_the_session_the_evidence_names_not_just_the_clock(db):
    from runtime.evidence.engine import EXT_SESSION

    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    participant = make_participant(db, org_id=org.id)
    anchor = _anchored(db, exp)
    earlier = _framed_session(db, exp, participant, level="expert", i=5, e=5, started_ago_s=7200, ended=True)
    _framed_session(db, exp, participant, level="novice", i=1, e=1, started_ago_s=600)  # covers "now"

    ev = _evidence(db, exp, participant)  # timestamp falls in the novice session's window
    ev.raw_statement = {"context": {"extensions": {EXT_SESSION: str(earlier)}}}
    db.flush()

    award_anchors_for_evidence(db=db, evidence=ev)

    award = db.query(AnchorAward).filter_by(anchor_id=anchor.id).one()
    assert award.context_json["level"] == "expert"  # the statement says which session it was


def test_a_session_id_for_someone_elses_session_is_not_trusted(db):
    from runtime.evidence.engine import EXT_SESSION

    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    me, other = make_participant(db, org_id=org.id), make_participant(db, org_id=org.id)
    anchor = _anchored(db, exp)
    theirs = _framed_session(db, exp, other, level="expert", i=5, e=5)
    mine = _framed_session(db, exp, me, level="novice", i=1, e=1, started_ago_s=600)

    ev = _evidence(db, exp, me)
    ev.raw_statement = {"context": {"extensions": {EXT_SESSION: str(theirs)}}}
    db.flush()
    award_anchors_for_evidence(db=db, evidence=ev)

    award = db.query(AnchorAward).filter_by(anchor_id=anchor.id).one()
    assert award.context_json["session_id"] == str(mine) and award.context_json["level"] == "novice"


# --- the report ------------------------------------------------------------------------------------------------------

def _recorded_session(db, world, level="competent"):
    from app.services.session_framing import choose_framing, load_descriptors

    profile, scales = load_descriptors("network_service_identification")
    c = choose_framing(profile, scales, assignment=None, perspective=None, level=level)
    import json

    return db.execute(
        text("INSERT INTO forgerange.experience_sessions"
             " (experience_id, participant_id, state, started_at, dreyfus_level, instruction_level,"
             "  environment_level, perspective, framing_source, framing_assigned_by, framing, framing_hash)"
             " VALUES (:e, :p, 'stopped', now(), :lvl, :i, :en, 'offensive', 'assigned', :by,"
             "  CAST(:f AS jsonb), :h) RETURNING id"),
        {"e": world.exp.id, "p": world.a.id, "lvl": level, "i": c.snapshot["instruction_level"],
         "en": c.snapshot["environment_level"], "by": world.instructor.id,
         "f": json.dumps(c.snapshot), "h": c.snapshot["descriptor_hash"]},
    ).scalar_one(), c.snapshot


def test_the_student_sees_the_level_and_what_it_meant_but_not_the_transforms(client, db, auth_as):
    from .play_helpers import build_world

    world = build_world(db, sessions=False)
    sid, snap = _recorded_session(db, world)
    auth_as(world.a_user)

    r = client.get(f"/api/read/sessions/{sid}/completion")
    assert r.status_code == 200, r.text
    f = r.json()["framing"]
    assert (f["level"], f["instruction_level"], f["environment_level"]) == ("competent", 3, 3)
    assert f["instruction_definition"] == snap["instruction_definition"]
    assert f["environment_definition"] == snap["environment_definition"]
    assert (f["perspective"], f["source"]) == ("offensive", "assigned")
    assert f["descriptor_hash"] == snap["descriptor_hash"]
    assert f["transforms"] is None and f["assigned_by"] is None  # would give the answer away


def test_staff_also_see_who_assigned_it_and_the_exact_transforms(client, db, auth_as):
    from .play_helpers import build_world

    world = build_world(db, sessions=False)
    sid, snap = _recorded_session(db, world)
    auth_as(world.instructor)

    f = client.get(f"/api/read/sessions/{sid}/completion").json()["framing"]
    assert f["assigned_by"] == str(world.instructor.id)
    assert f["transforms"] == snap["transforms"] and f["transforms"]


def test_a_session_with_no_framing_reports_none(client, db, auth_as):
    from .play_helpers import build_world

    world = build_world(db)  # plain running sessions, no framing
    auth_as(world.a_user)
    assert client.get(f"/api/read/sessions/{world.a_session}/completion").json()["framing"] is None


# --- the requirement API ---------------------------------------------------------------------------------------------------

def test_a_requirement_is_just_a_skill_and_a_level(client, db, auth_as):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    anchor = make_anchor(db, exp.id)
    skill = make_skill(db)
    make_skill_rule(db, skill.id, {}, level="competent")
    teacher = make_real_user(db, RoleType.instructor, org.id)
    db.commit()
    auth_as(teacher)

    r = client.post(
        f"/api/anchors/{anchor.id}/context-requirements",
        json={"skill_id": str(skill.id), "dreyfus_level": "competent"},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["dreyfus_level"] == "competent"
    assert "min_instruction_scaffolding" not in body and "min_environment_ambiguity" not in body



# --- levels the infrastructure cannot build yet are refused up front ----------------------------------------

def test_a_level_that_cannot_be_built_yet_is_refused_when_the_session_starts(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    r = _start(client, exp, level="competent")  # needs distractor hosts: not implemented
    assert r.status_code == 422, r.text
    assert "cannot be provisioned" in r.json()["detail"] and "add_host" in r.json()["detail"]
    n = db.execute(text("SELECT count(*) FROM forgerange.experience_sessions WHERE experience_id = :e"),
                   {"e": exp.id}).scalar_one()
    assert n == 0  # nothing was queued


def test_the_refusal_names_the_missing_template_capability(client, db, auth_as, play):
    exp, _, _ = _setup(db, auth_as)
    detail = _start(client, exp, level="expert").json()["detail"]
    assert "nftables" in detail  # the real gap in today's ubuntu-ssh


def test_novice_and_advanced_beginner_can_be_started(client, db, auth_as, play):
    exp, participant, _ = _setup(db, auth_as)
    assert _start(client, exp, level="novice").status_code == 201


def test_an_instructor_cannot_assign_a_level_that_cannot_be_built(client, db, auth_as):
    _, _, eid = _teacher_and_enrolment(db, auth_as)
    r = _put(client, eid, assigned_level="proficient")
    assert r.status_code == 422 and "cannot be provisioned" in r.json()["detail"]
    assert _put(client, eid, assigned_level="novice").status_code == 200


def test_the_recorded_snapshot_is_what_the_engine_will_read(client, db, auth_as, play):
    from runtime.repositories.session_repository import SessionRepository

    exp, _, _ = _setup(db, auth_as)
    sid = _start(client, exp, level="advanced_beginner").json()["session_id"]
    framing = SessionRepository(db).get_framing(sid)
    assert framing["level"] == "advanced_beginner" and framing["transforms"]
    legacy = _setup(db, auth_as, metadata={})[0]
    sid2 = _start(client, legacy).json()["session_id"]
    assert SessionRepository(db).get_framing(sid2) is None


# --- engine events must not leak the answer to students --------------------------------------------------------

ENGINE_EVENTS = [
    ("guest_ready", {"host": "target-01"}),
    ("transform_applied", {"kind": "ensure_service", "params": {"port": 64322}}),
    ("framing_applied", {"hosts": {"target-01": {"port": 64322, "banner": "secret banner"}}}),
    ("error", {"stage": "provisioning", "detail": "sshd is not listening on 64322"}),
]


def _with_engine_events(db, world):
    import json

    sid, _ = _recorded_session(db, world)
    for etype, md in ENGINE_EVENTS + [("marked_done", {})]:
        db.execute(
            text("INSERT INTO forgerange.session_events (session_id, event_type, actor_type, metadata_json)"
                 " VALUES (:s, :t, 'system', CAST(:m AS jsonb))"),
            {"s": sid, "t": etype, "m": json.dumps(md)},
        )
    return sid


def test_a_student_does_not_see_the_engines_events(client, db, auth_as):
    from .play_helpers import build_world

    world = build_world(db, sessions=False)
    sid = _with_engine_events(db, world)
    auth_as(world.a_user)

    body = client.get(f"/api/read/sessions/{sid}/completion").json()
    kinds = {e["event_type"] for e in body["events"]}
    from runtime.transform_engine import ENGINE_EVENT_TYPES

    assert "marked_done" in kinds                      # ordinary events are still shown
    assert not kinds & ENGINE_EVENT_TYPES              # the build internals are not
    err = next(e for e in body["events"] if e["event_type"] == "error")
    assert err["metadata_json"] is None                # the error is shown, its detail is not
    assert "64322" not in str(body) and "secret banner" not in str(body)


def test_staff_do_see_the_engines_events(client, db, auth_as):
    from .play_helpers import build_world

    world = build_world(db, sessions=False)
    sid = _with_engine_events(db, world)
    auth_as(world.instructor)

    kinds = {e["event_type"] for e in client.get(f"/api/read/sessions/{sid}/completion").json()["events"]}
    assert {t for t, _ in ENGINE_EVENTS} <= kinds



# --- the database's closed set of event types ----------------------------------------------------------------------------

def test_every_event_type_the_code_writes_is_allowed_by_the_live_constraint(db):
    """The fakes cannot see the database's CHECK on session_events.event_type, which is how
    the engine's event types were once missing from it. This reads the real constraint."""
    from runtime.tests.fakes import DB_EVENT_TYPES
    from runtime.transform_engine import ENGINE_EVENT_TYPES

    definition = db.execute(text(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'session_events_event_type_check'"
    )).scalar_one()
    in_db = {w for w in re.findall(r"'([a-z_]+)'::text", definition)}
    assert ENGINE_EVENT_TYPES <= in_db, f"not allowed by the database: {ENGINE_EVENT_TYPES - in_db}"
    assert in_db == set(DB_EVENT_TYPES), "the fake's list has drifted from the database's"
