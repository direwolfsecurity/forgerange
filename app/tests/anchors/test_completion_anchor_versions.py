#/app/tests/anchors/test_completion_anchor_versions.py
#
# The completion view must show which anchor VERSION produced each award.
# After an awarded anchor is copied (migration 006), the original is retired
# and a new version holds the key — a session played against the original
# still has to show the original, not its successor.

import json
from uuid import uuid4

from sqlalchemy import text

from app.models.enums import RoleType
from runtime.evidence.engine import EXT_SESSION

from .helpers import (
    make_user,
    make_org,
    make_experience,
    make_anchor,
    make_participant,
    make_award,
)


def _session_with_evidence(db, experience_id, participant_id):
    session_id = uuid4()
    db.execute(
        text(
            """
            INSERT INTO forgerange.experience_sessions
                (id, experience_id, participant_id, state, started_at, ended_at)
            VALUES (:id, :exp, :p, 'stopped', now(), now())
            """
        ),
        {"id": session_id, "exp": experience_id, "p": participant_id},
    )
    evidence_id = uuid4()
    statement = {"context": {"extensions": {EXT_SESSION: str(session_id)}}}
    db.execute(
        text(
            """
            INSERT INTO forgerange.evidence_records
                (id, participant_id, experience_id, lrs_statement_id, verb_iri,
                 object_iri, statement_timestamp, lrs_stored_at, raw_statement)
            VALUES (:id, :p, :exp, :stmt, 'urn:verb:x', 'urn:obj:x', now(), now(),
                    CAST(:raw AS jsonb))
            """
        ),
        {
            "id": evidence_id,
            "p": participant_id,
            "exp": experience_id,
            "stmt": uuid4(),
            "raw": json.dumps(statement),
        },
    )
    return session_id, evidence_id


def test_completion_shows_the_version_that_produced_the_award(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    scan = make_anchor(db, experience_id=exp.id, key="scan", name="Scan v1")
    make_anchor(db, experience_id=exp.id, key="report", name="Report")
    participant = make_participant(db, org_id=org.id)
    session_id, evidence_id = _session_with_evidence(db, exp.id, participant.id)
    make_award(
        db,
        anchor_id=scan.id,
        participant_id=participant.id,
        evidence_record_id=evidence_id,
    )
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))

    # The author revises the awarded anchor: copy, then edit the copy.
    copy = client.post(f"/api/anchors/{scan.id}/copy")
    assert copy.status_code == 201, copy.text
    res = client.patch(f"/api/anchors/{copy.json()['id']}", json={"name": "Scan v2"})
    assert res.status_code == 200, res.text

    res = client.get(f"/api/read/sessions/{session_id}/completion")
    assert res.status_code == 200, res.text
    intent = {a["anchor_key"]: a for a in res.json()["intent"]}

    # One row per key; the awarded key shows the retired original.
    assert sorted(intent) == ["report", "scan"]
    assert len(res.json()["intent"]) == 2

    awarded = intent["scan"]
    assert awarded["anchor_id"] == str(scan.id)
    assert awarded["anchor_name"] == "Scan v1"
    assert awarded["anchor_version"] == 1
    assert awarded["retired"] is True
    assert awarded["awarded"] is True
    assert awarded["awarded_at"]

    other = intent["report"]
    assert other["awarded"] is False
    assert other["anchor_version"] == 1
    assert other["retired"] is False


def test_completion_of_a_later_session_shows_the_new_version(auth_as, db, client):
    org = make_org(db)
    exp = make_experience(db, org_id=org.id)
    scan = make_anchor(db, experience_id=exp.id, key="scan", name="Scan v1")
    earlier = make_participant(db, org_id=org.id)
    make_award(db, anchor_id=scan.id, participant_id=earlier.id)
    db.commit()

    auth_as(make_user(RoleType.admin, org_id=org.id))
    copy = client.post(f"/api/anchors/{scan.id}/copy").json()

    # A different participant plays after the revision and has no award yet.
    later = make_participant(db, org_id=org.id)
    session_id, _ = _session_with_evidence(db, exp.id, later.id)
    db.commit()

    res = client.get(f"/api/read/sessions/{session_id}/completion")
    assert res.status_code == 200, res.text
    intent = res.json()["intent"]
    assert [a["anchor_id"] for a in intent] == [copy["id"]]
    assert intent[0]["anchor_version"] == 2
    assert intent[0]["source_anchor_id"] == str(scan.id)
    assert intent[0]["retired"] is False
    assert intent[0]["awarded"] is False
