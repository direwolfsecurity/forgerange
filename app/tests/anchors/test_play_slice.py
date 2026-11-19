# The anchor play slice, walked end to end (PROVISIONAL design; see
# docs/anchor_play_slice_plan.md):
#
#   author -> session -> player sees prompts -> claims (right, wrong, and
#   another session's flag) -> awards -> skill assertion via the automatic
#   awarder (0i) -> completion view -> xAPI statements sent.
#
# The LRS is a recording fake; the live-LRS check is a separate smoke.

import json
from uuid import UUID

from sqlalchemy import text

from app.services.anchor_play import VERB_ATTEMPTED, VERB_CLAIMED

from .helpers import make_anchor_rule
from .play_helpers import author_anchor, build_world, install_fake_lrs, require_skill

OBSERVED_VERB = "urn:verb:observed"
OBSERVED_PREFIX = "urn:obj:zeek/"


def _rows(db, sql, **params):
    return db.execute(text(sql), params).mappings().all()


def _awards(db, participant_id):
    return _rows(
        db,
        "SELECT a.anchor_id, k.key FROM forgerange.anchor_awards a "
        "JOIN forgerange.anchors k ON k.id = a.anchor_id "
        "WHERE a.participant_id = :p",
        p=participant_id,
    )


def _claim(client, auth_as, user, session_id, value, **extra):
    auth_as(user)
    return client.post(
        f"/api/play/sessions/{session_id}/claims",
        json={"value": value, **extra},
    )


def _author_slice(client, auth_as, db, world):
    """One listed flag anchor, one listed answer anchor, one observed anchor."""
    flag = author_anchor(
        client, auth_as, world, key="flag-anchor", name="Find the flag",
        prompt="A flag is hidden in your environment. Find it.",
        claim_type="flag",
    )
    answer = author_anchor(
        client, auth_as, world, key="answer-anchor", name="Name the port",
        prompt="Which port was the beacon calling out on?",
        claim_type="answer",
        claim_spec={"mode": "exact", "accepted": ["Port 8443"]},
    )
    observed = author_anchor(
        client, auth_as, world, key="observed-anchor", name="Reach the target",
        prompt="Connect to the target host.",
        claim_type="observed",
    )
    for r in (flag, answer, observed):
        assert r.status_code == 201, r.text
    ids = {k: UUID(r.json()["id"]) for k, r in
           (("flag", flag), ("answer", answer), ("observed", observed))}

    # The observed anchor's rule is author-written against sensor evidence.
    make_anchor_rule(
        db, ids["observed"], match_verb_iri=OBSERVED_VERB,
        match_object_iri_prefix=OBSERVED_PREFIX,
    )
    for anchor_id in ids.values():
        require_skill(db, anchor_id, world.skill.id)
    return ids, flag.json(), answer.json()


def test_walk_the_slice(client, auth_as, db, monkeypatch):
    lrs = install_fake_lrs(monkeypatch)
    world = build_world(db)
    ids, flag_body, answer_body = _author_slice(client, auth_as, db, world)

    # Authoring created the rule that lets the matcher award a claim.
    assert [r["match_verb_iri"] for r in flag_body["rules"]] == [VERB_CLAIMED]
    assert [r["match_verb_iri"] for r in answer_body["rules"]] == [VERB_CLAIMED]
    # The instructor (content:write) sees the answer key.
    assert answer_body["claim_spec"]["accepted"] == ["Port 8443"]

    # --- the player sees prompts, never the answer key, rules or flags ---
    auth_as(world.a_user)
    r = client.get(f"/api/play/sessions/{world.a_session}/anchors")
    assert r.status_code == 200, r.text
    listed = r.json()
    assert {a["name"] for a in listed} == {
        "Find the flag", "Name the port", "Reach the target"
    }
    assert all(a["prompt"] and a["status"] == "open" for a in listed)
    assert all(a["attempts_remaining"] == 10 for a in listed)
    for forbidden in ("claim_spec", "Port 8443", "rules", "FR{"):
        assert forbidden not in r.text

    # --- the owning player cannot read the flags; the instructor can ---
    assert client.get(f"/api/sessions/{world.a_session}/flags").status_code == 404
    auth_as(world.instructor)
    flags_a = client.get(f"/api/sessions/{world.a_session}/flags").json()
    flags_b = client.get(f"/api/sessions/{world.b_session}/flags").json()
    assert len(flags_a) == len(flags_b) == 1
    assert flags_a[0]["flag"] != flags_b[0]["flag"]
    flag_a, flag_b = flags_a[0]["flag"], flags_b[0]["flag"]

    # --- wrong answer: recorded, no award ---
    r = _claim(client, auth_as, world.a_user, world.a_session, "Port 80",
               anchor_id=str(ids["answer"]), proof="I looked at the pcap")
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "rejected" and r.json()["awarded"] is False
    assert _awards(db, world.a.id) == []

    # --- right answer (normalized): awarded ---
    r = _claim(client, auth_as, world.a_user, world.a_session, "  port   8443 ",
               anchor_id=str(ids["answer"]))
    assert r.json()["outcome"] == "accepted" and r.json()["awarded"] is True

    # --- another session's flag: a contradiction, no award ---
    r = _claim(client, auth_as, world.a_user, world.a_session, flag_b)
    assert r.status_code == 200
    body = r.json()
    assert body["outcome"] == "contradiction" and body["awarded"] is False
    assert body["reason"] == "This flag belongs to another session."
    assert body["anchor_id"] is None  # names nothing
    assert {k for _, k in [(x["anchor_id"], x["key"]) for x in _awards(db, world.a.id)]} == {"answer-anchor"}

    # --- an unknown value matches no flag ---
    r = _claim(client, auth_as, world.a_user, world.a_session, "FR{guess}")
    assert r.json()["outcome"] == "rejected"

    # --- own flag, with no anchor named: awarded ---
    r = _claim(client, auth_as, world.a_user, world.a_session, flag_a)
    assert r.json()["outcome"] == "accepted" and r.json()["awarded"] is True
    # ... and idempotent
    r = _claim(client, auth_as, world.a_user, world.a_session, flag_a)
    assert r.json()["outcome"] == "already_awarded"

    # --- observed: sensor evidence through the ordinary ingest ---
    auth_as(world.instructor)  # POST /api/evidence/xapi is staff/service only
    from app.services import evidence_ingest
    from app.schemas.xapi import XAPIStatementIn
    import asyncio

    asyncio.run(evidence_ingest.ingest_statement(db, XAPIStatementIn(**{
        "actor": {"account": {"homePage": "https://forgerange.local",
                              "name": str(world.a.id)}},
        "verb": {"id": OBSERVED_VERB},
        "object": {"id": OBSERVED_PREFIX + "flow-1"},
        "context": {"extensions": {
            "https://forgerange.local/extensions/experience_id": str(world.exp.id),
            "https://forgerange.local/extensions/session_id": str(world.a_session),
        }},
    })))

    # --- awards: all three, once each; B holds none ---
    keys = sorted(x["key"] for x in _awards(db, world.a.id))
    assert keys == ["answer-anchor", "flag-anchor", "observed-anchor"]
    assert _awards(db, world.b.id) == []

    # --- skill assertion came from the automatic awarder (0i) ---
    assert _rows(
        db,
        "SELECT dreyfus_level FROM forgerange.skill_assertions "
        "WHERE participant_id = :p AND skill_id = :s",
        p=world.a.id, s=world.skill.id,
    )[0]["dreyfus_level"] == "novice"
    assert _rows(
        db,
        "SELECT 1 FROM forgerange.skill_assertions WHERE participant_id = :p",
        p=world.b.id,
    ) == []

    # --- the student's completion view ---
    auth_as(world.a_user)
    r = client.get(f"/api/read/sessions/{world.a_session}/completion")
    assert r.status_code == 200, r.text
    view = r.json()
    outcomes = [c["outcome"] for c in view["claims"]]
    assert outcomes == [
        "rejected", "accepted", "contradiction", "rejected",
        "accepted", "already_awarded",
    ]
    assert [c["proof_text"] for c in view["claims"]][0] == "I looked at the pcap"
    assert all(i["awarded"] for i in view["intent"])
    assert all(i["anchor_version"] == 1 for i in view["intent"])
    assert len(view["contradictions"]) == 1
    note = view["contradictions"][0]
    assert note["message"] == "This flag belongs to another session."
    # No identity for the student.
    assert note["flag_owner_session_id"] is None
    assert note["flag_owner_participant_id"] is None
    assert str(world.b_session) not in r.text and str(world.b.id) not in r.text

    # --- the instructor sees full detail, and the contradictions list ---
    auth_as(world.instructor)
    r = client.get(f"/api/read/sessions/{world.a_session}/completion")
    staff_note = r.json()["contradictions"][0]
    assert staff_note["flag_owner_session_id"] == str(world.b_session)
    assert staff_note["flag_owner_participant_id"] == str(world.b.id)

    r = client.get(f"/api/anchors/experiences/{world.exp.id}/contradictions")
    assert r.status_code == 200
    (row,) = r.json()
    assert row["claimant_participant_id"] == str(world.a.id)
    assert row["flag_owner_participant_id"] == str(world.b.id)

    # --- the other player cannot open this completion view ---
    auth_as(world.b_user)
    assert client.get(f"/api/read/sessions/{world.a_session}/completion").status_code == 404
    assert client.get(f"/api/play/sessions/{world.a_session}/anchors").status_code == 404

    # --- xAPI statements went to the LRS ---
    claimed = [s for s in lrs.statements if s["verb"]["id"] == VERB_CLAIMED]
    attempted = [s for s in lrs.statements if s["verb"]["id"] == VERB_ATTEMPTED]
    # right answer, own flag, and the repeat of an awarded flag (a correct
    # claim, so `claimed`; the awarder does not award twice)
    assert len(claimed) == 3
    # wrong answer, contradiction, unknown flag
    assert len(attempted) == 3
    assert all(s["result"]["success"] is False for s in attempted)
    outcomes_sent = sorted(
        s["context"]["extensions"]["https://forgerange.local/extensions/claim_outcome"]
        for s in attempted
    )
    assert outcomes_sent == ["contradiction", "rejected", "rejected"]
    blob = json.dumps(lrs.statements)
    assert "Port 8443" not in blob          # the answer key is never sent
    assert flag_a not in blob and flag_b not in blob  # nor flag values
    # Each statement is recorded as evidence with its LRS id.
    claims = _rows(db, "SELECT evidence_record_id FROM forgerange.anchor_claims "
                       "WHERE session_id = :s", s=world.a_session)
    assert len(claims) == 6 and all(c["evidence_record_id"] for c in claims)
