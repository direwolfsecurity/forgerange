"""Network maps: load a pack -> try -> map -> hint -> answer (read) / board -> check (build)."""

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack, LearnAttempt
from app.services.learn.netmap.readmap import make

from .helpers import make_org, make_user
from .netmap_helpers import build_map, netmap_meta, netmap_zip, read_map


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture(autouse=True)
def empty_library(db):
    db.query(ContentPack).delete()
    db.flush()


def load(client, packs, keys):
    r = client.post("/api/learn/library/upload",
                    files={"file": ("learn-main.zip", netmap_zip(packs), "application/zip")})
    assert r.status_code == 200, r.text
    preview = r.json()
    r = client.post("/api/learn/library/load", json={
        "token": preview["token"], "source": "upload", "source_ref": "learn-main.zip", "keys": keys})
    return preview, r


def facts_of(db, attempt_id):
    attempt = db.get(LearnAttempt, attempt_id)
    pack = db.get(ContentPack, attempt.content_pack_id)
    return make(pack.settings, attempt.seed).facts


def test_read_map_loop(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)

    auth_as(teacher)
    bad = read_map()
    bad["questions"][0]["answer"] = "you.nothing"
    preview, r = load(client, {"test-map": (netmap_meta(), read_map()), "bad-map": (netmap_meta("bad-map"), bad)},
                      ["test-map"])
    assert {p["key"]: p["status"] for p in preview["packs"]} == {"test-map": "new", "bad-map": "invalid"}
    assert r.status_code == 200, r.text
    pack_id = r.json()[0]["id"]
    assert r.json()[0]["type"] == "netmap" and r.json()[0]["items"] == 4

    auth_as(alice)
    attempt = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    aid = attempt["id"]
    out = client.get(f"/api/learn/attempts/{aid}/map").json()
    assert out["mode"] == "read" and out["cols"] == 12 and len(out["zones"]) == 4
    you = next(d for d in out["devices"] if d["you"])
    facts = facts_of(db, aid)
    assert you["labels"] == [facts["you.cidr"].value]
    questions = {q["id"]: q for q in out["questions"]}
    assert all(q["answer"] is None and q["explain"] is None for q in questions.values())
    assert questions["gateway"]["ask"] == "You are PC-2. What is your default gateway?"
    assert questions["click-gateway"]["kind"] == "device"
    assert questions["web-zone"]["choices"] == ["Outside", "Edge", "DMZ", "Inside"]

    # Bob can't see or answer Alice's try.
    auth_as(bob)
    assert client.get(f"/api/learn/attempts/{aid}/map").status_code == 404
    auth_as(alice)

    r = client.post(f"/api/learn/attempts/{aid}/map/answer", json={"question_id": "gateway", "answer": "banana"})
    assert r.status_code == 422
    r = client.post(f"/api/learn/attempts/{aid}/map/answer", json={"question_id": "gateway", "answer": "10.9.9.9"})
    assert r.json()["right"] is False and r.json()["message"] == "Not it. One more try."
    r = client.post(f"/api/learn/attempts/{aid}/map/answer",
                    json={"question_id": "gateway", "answer": facts["you.gateway"].value}).json()
    gateway = next(q for q in r["exercise"]["questions"] if q["id"] == "gateway")
    assert r["right"] and gateway["earned"] == 0.5 and gateway["answer"] == facts["you.gateway"].value
    assert gateway["explain"].startswith(facts["fw.name"].value)

    r = client.post(f"/api/learn/attempts/{aid}/map/answer", json={"question_id": "click-gateway", "answer": "pc1"})
    assert r.json()["exercise"]["questions"][1]["given"] == ["PC-1"]
    r = client.post(f"/api/learn/attempts/{aid}/map/answer",
                    json={"question_id": "click-gateway", "answer": "edge-1"}).json()
    closed = r["exercise"]["questions"][1]
    assert closed["state"] == "wrong" and closed["answer_device"] == "fw"

    r = client.post(f"/api/learn/attempts/{aid}/map/hint", json={"question_id": "mask"})
    assert r.status_code == 404  # no hint on that one
    r = client.post(f"/api/learn/attempts/{aid}/map/answer",
                    json={"question_id": "mask", "answer": facts["you.mask"].value}).json()
    assert r["exercise"]["questions"][2]["earned"] == 2
    r = client.post(f"/api/learn/attempts/{aid}/map/answer", json={"question_id": "web-zone", "answer": "dmz"}).json()
    done = r["exercise"]["attempt"]
    assert done["done"] and done["known"] == 3 and done["score"] == round(100 * 3.5 / 5)
    r = client.post(f"/api/learn/attempts/{aid}/map/answer", json={"question_id": "mask", "answer": "1.1.1.1"})
    assert r.status_code == 409
    assert client.post(f"/api/learn/attempts/{aid}/map/check", json={"at": {}, "links": []}).status_code == 409

    # A new version of the pack: the open try must restart.
    second = client.post(f"/api/learn/packs/{pack_id}/attempts").json()["id"]
    auth_as(teacher)
    load(client, {"test-map": (netmap_meta(version="1.1.0"), read_map())}, ["test-map"])
    auth_as(alice)
    assert client.get(f"/api/learn/attempts/{second}/map").status_code == 409


def test_build_map_loop(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    auth_as(teacher)
    _, r = load(client, {"test-build": (netmap_meta("test-build"), build_map())}, ["test-build"])
    assert r.status_code == 200, r.text
    pack_id = r.json()[0]["id"]

    auth_as(alice)
    aid = client.post(f"/api/learn/packs/{pack_id}/attempts").json()["id"]
    out = client.get(f"/api/learn/attempts/{aid}/map").json()
    assert out["mode"] == "build" and out["checks"] == 0 and out["checks_max"] == 3
    assert out["solution"] is None and out["explain"] is None
    assert [d["fixed"] for d in out["devices"]] == [True, False, False, False, False, False]
    assert all(g["met"] is None and g["hint"] is None for g in out["goals"])

    r = client.put(f"/api/learn/attempts/{aid}/map/board", json={"at": {"router": [1, 1]}, "links": []})
    assert r.status_code == 422
    board = {"at": {"router": [4, 1], "firewall": [4, 4], "web": [10, 6]}, "links": [["internet", "router"]]}
    r = client.put(f"/api/learn/attempts/{aid}/map/board", json=board).json()
    assert r["devices"][1]["at"] == [4, 1] and r["links"] == [["internet", "router"]] and r["checks"] == 0

    r = client.post(f"/api/learn/attempts/{aid}/map/check", json=board).json()
    assert r["checks"] == 1 and [g["met"] for g in r["goals"]] == [False, False, False, False]
    r = client.post(f"/api/learn/attempts/{aid}/map/hint", json={"question_id": "web-dmz"}).json()
    assert r["goals"][1]["hint"] == "Top right."
    assert client.post(f"/api/learn/attempts/{aid}/map/answer",
                       json={"question_id": "edge", "answer": "x"}).status_code == 409

    pack = db.get(ContentPack, pack_id)
    good = pack.settings["solution"]
    r = client.post(f"/api/learn/attempts/{aid}/map/check", json=good).json()
    assert r["attempt"]["done"] and all(g["met"] for g in r["goals"])
    assert r["attempt"]["score"] == round(100 * 2 / 4)  # all met on check 2; half points each
    assert r["solution"] == good and r["explain"]
    assert client.post(f"/api/learn/attempts/{aid}/map/check", json=good).status_code == 409
