"""Paths: load from a zip, students see their team's progress without the
teacher notes, teachers sign steps off for teams in their own organization."""

import pytest

from app.models.enums import RoleType
from app.models.path import ContentPath, PathSignoff

from .helpers import learn_zip, make_org, make_team, make_user, path_files, path_meta


@pytest.fixture(autouse=True)
def empty(db):
    db.query(PathSignoff).delete()
    db.query(ContentPath).delete()
    db.flush()


def _upload(client, data, name="learn-main.zip"):
    return client.post("/api/paths/library/upload", files={"file": (name, data, "application/zip")})


@pytest.fixture
def school(db):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)
    team = make_team(db, org, alice, bob, name="Acme")
    return {"org": org, "teacher": teacher, "alice": alice, "bob": bob, "team": team}


def _load(client, auth_as, school):
    auth_as(school["teacher"])
    answer = _upload(client, learn_zip({"test-ladder": path_files()}))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["problems"] == []
    return body["loaded"][0]["id"]


def test_load_list_and_detail(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    auth_as(school["alice"])
    listed = client.get("/api/paths").json()
    assert [p["key"] for p in listed] == ["test-ladder"] and listed[0]["steps"] == 2

    detail = client.get(f"/api/paths/{path_id}").json()
    assert detail["team_name"] == "Acme" and detail["teacher"] is False
    assert detail["next_step"] == "tier-1"
    assert "Secret" not in detail["intro"]
    assert [g["id"] for g in detail["guides"]] == ["service-checks"]   # red-side is for teachers
    step = detail["step_list"][0]
    assert step["learn"][0]["key"] == "test-ports" and step["learn"][0]["id"] is None  # not loaded here
    assert detail["doc_files"]["tier-01.md"] == "tier-1"


def test_student_doc_has_no_instructor_notes(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    auth_as(school["alice"])
    doc = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert "Common mistake" not in doc["markdown"] and "## Check" in doc["markdown"]
    assert client.get(f"/api/paths/{path_id}/docs/red-side").status_code == 404

    auth_as(school["teacher"])
    doc = client.get(f"/api/paths/{path_id}/docs/tier-1").json()
    assert "Common mistake" in doc["markdown"]
    assert client.get(f"/api/paths/{path_id}/docs/red-side").status_code == 200


def test_signoff_shows_for_the_whole_team(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    answer = client.put(f"/api/paths/{path_id}/signoffs",
                        json={"step_id": "tier-1", "team_id": str(school["team"].id), "passed": True, "note": "C1-C4"})
    assert answer.status_code == 200, answer.text
    assert [c["step_id"] for c in answer.json()["passed"]] == ["tier-1"]

    auth_as(school["bob"])
    detail = client.get(f"/api/paths/{path_id}").json()
    assert detail["step_list"][0]["passed"] is True and detail["step_list"][0]["note"] == "C1-C4"
    assert detail["next_step"] == "tier-2" and detail["passed"] == 1

    auth_as(school["teacher"])
    grid = client.get(f"/api/paths/{path_id}/teams").json()
    assert [t["name"] for t in grid["teams"]] == ["Acme"]
    assert [s["id"] for s in grid["steps"]] == ["tier-1", "tier-2"]

    client.put(f"/api/paths/{path_id}/signoffs",
               json={"step_id": "tier-1", "team_id": str(school["team"].id), "passed": False})
    auth_as(school["alice"])
    assert client.get(f"/api/paths/{path_id}").json()["passed"] == 0


def test_students_cannot_sign_off_or_load(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    auth_as(school["alice"])
    answer = client.put(f"/api/paths/{path_id}/signoffs",
                        json={"step_id": "tier-1", "team_id": str(school["team"].id), "passed": True})
    assert answer.status_code == 403
    assert client.get(f"/api/paths/{path_id}/teams").status_code == 403
    assert _upload(client, learn_zip({"test-ladder": path_files()})).status_code == 403


def test_no_signoff_for_another_orgs_team(client, auth_as, school, db):
    path_id = _load(client, auth_as, school)
    other = make_team(db, make_org(db), name="Elsewhere")
    answer = client.put(f"/api/paths/{path_id}/signoffs",
                        json={"step_id": "tier-1", "team_id": str(other.id), "passed": True})
    assert answer.status_code == 404
    grid = client.get(f"/api/paths/{path_id}/teams").json()
    assert "Elsewhere" not in [t["name"] for t in grid["teams"]]


def test_unknown_step(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    answer = client.put(f"/api/paths/{path_id}/signoffs",
                        json={"step_id": "tier-9", "team_id": str(school["team"].id), "passed": True})
    assert answer.status_code == 422


def test_hidden_path(client, auth_as, school):
    path_id = _load(client, auth_as, school)
    assert client.put(f"/api/paths/{path_id}/active", json={"active": False}).status_code == 200
    auth_as(school["alice"])
    assert client.get("/api/paths").json() == []
    assert client.get(f"/api/paths/{path_id}").status_code == 404


def test_bad_path_is_reported_and_reload_updates(client, auth_as, school):
    auth_as(school["teacher"])
    broken = path_meta(version="1.0")
    answer = _upload(client, learn_zip({"test-ladder": path_files(broken)})).json()
    assert answer["loaded"] == [] and answer["problems"][0]["key"] == "test-ladder"

    _upload(client, learn_zip({"test-ladder": path_files()}))
    newer = path_meta(version="1.1.0", title="Test ladder two")
    answer = _upload(client, learn_zip({"test-ladder": path_files(newer)})).json()
    assert answer["loaded"][0]["version"] == "1.1.0"
    assert [p["title"] for p in client.get("/api/paths").json()] == ["Test ladder two"]
