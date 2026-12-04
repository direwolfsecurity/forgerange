"""PCAP exercise: load a pack -> try -> download -> hint -> answer -> try again."""

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack, LearnAttempt
from app.services.learn.pcap.registry import generate, generate_for, scenario_for
from app.services.learn.pcap.pcapfile import read_pcap

from .helpers import arp_exercise, http_login_exercise, make_org, make_user, pcap_meta, pcap_zip


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture(autouse=True)
def empty_library(db):
    db.query(ContentPack).delete()
    db.flush()


def load_pack(client, data, keys):
    r = client.post("/api/learn/library/upload", files={"file": ("learn-main.zip", data, "application/zip")})
    assert r.status_code == 200, r.text
    preview = r.json()
    r = client.post("/api/learn/library/load", json={
        "token": preview["token"], "source": "upload", "source_ref": "learn-main.zip", "keys": keys})
    return preview, r


def facts_of(db, attempt_id):
    attempt = db.get(LearnAttempt, attempt_id)
    pack = db.get(ContentPack, attempt.content_pack_id)
    return generate(pack.settings["scenario"], pack.settings["options"], attempt.seed).facts


def test_the_whole_loop(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)

    auth_as(teacher)
    bad = arp_exercise()
    bad["questions"][0]["answer"] = "attacker_mac"
    preview, r = load_pack(client, pcap_zip({"test-arp": (pcap_meta(), arp_exercise()),
                                             "bad-arp": (pcap_meta("bad-arp"), bad)}), ["test-arp"])
    assert {p["key"]: p["status"] for p in preview["packs"]} == {"test-arp": "new", "bad-arp": "invalid"}
    assert r.status_code == 200, r.text
    pack_id = r.json()[0]["id"]
    assert r.json()[0]["type"] == "pcap" and r.json()[0]["items"] == 3

    # Alice starts a try. The pack itself shows no answers.
    auth_as(alice)
    detail = client.get(f"/api/learn/packs/{pack_id}").json()
    assert detail["type"] == "pcap" and detail["cards"] == []
    attempt = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    aid = attempt["id"]
    facts = facts_of(db, aid)

    ex = client.get(f"/api/learn/attempts/{aid}/exercise").json()
    assert ex["intro"] == "Open the capture in Wireshark." and ex["frames"] == []
    q1 = ex["questions"][0]
    assert facts["target_ip"].value in q1["ask"]
    assert q1["kind"] == "mac" and q1["tries_left"] == 2 and q1["hint"] is None and q1["reveal"] is None
    assert facts["target_mac"].value not in str(ex)  # no answer leaves the server while open
    assert ex["questions"][2]["choices"] == ["Apple", "Dell", "Google", "Raspberry Pi", "VMware"]

    # The capture: a real pcap, the same every time for this try, private to Alice.
    pcap = client.get(f"/api/learn/attempts/{aid}/capture.pcap")
    assert pcap.status_code == 200 and pcap.headers["content-type"] == "application/vnd.tcpdump.pcap"
    assert len(read_pcap(pcap.content)) == ex["frame_count"]
    assert client.get(f"/api/learn/attempts/{aid}/capture.pcap").content == pcap.content
    auth_as(bob)
    assert client.get(f"/api/learn/attempts/{aid}/capture.pcap").status_code == 404
    assert client.post(f"/api/learn/attempts/{aid}/answer",
                       json={"question_id": "how-many", "answer": "1"}).status_code == 404
    auth_as(alice)

    # The wrong shape does not use up a try.
    r = client.post(f"/api/learn/attempts/{aid}/answer", json={"question_id": "who-answered", "answer": "banana"})
    assert r.status_code == 422 and "MAC" in r.json()["detail"]

    # Wrong, then a hint, then right: half points.
    r = client.post(f"/api/learn/attempts/{aid}/answer",
                    json={"question_id": "who-answered", "answer": "00:00:00:00:00:01"}).json()
    assert r["right"] is False and r["exercise"]["questions"][0]["tries_left"] == 1
    r = client.post(f"/api/learn/attempts/{aid}/hint", json={"question_id": "who-answered"}).json()
    assert r["questions"][0]["hint"] == "Replies have opcode 2."
    r = client.post(f"/api/learn/attempts/{aid}/answer",
                    json={"question_id": "who-answered", "answer": facts["target_mac"].value.upper()}).json()
    q1 = r["exercise"]["questions"][0]
    assert r["right"] and q1["state"] == "right" and q1["earned"] == 1
    where = q1["reveal"]["where"]
    assert q1["reveal"]["answer"] == facts["target_mac"].value
    assert where["frame"] == facts["target_mac"].frame and where["field"] == "arp.src.hw_mac"
    assert where["hex"][where["offset"] * 2:(where["offset"] + 6) * 2] == facts["target_mac"].value.replace(":", "")
    assert f"Frame {facts['reply_frame'].value}" in q1["reveal"]["explain"]
    assert client.post(f"/api/learn/attempts/{aid}/answer",
                       json={"question_id": "who-answered", "answer": "x"}).status_code == 409

    # Out of tries: the answer is shown.
    for wrong in ("1", "2"):
        r = client.post(f"/api/learn/attempts/{aid}/answer", json={"question_id": "how-many", "answer": wrong}).json()
    if r["right"] is False:
        assert r["exercise"]["questions"][1]["state"] == "wrong"
        assert r["exercise"]["questions"][1]["reveal"]["answer"] == facts["frame_count"].value

    # Last question right first time: the try is done; the packet list opens up.
    r = client.post(f"/api/learn/attempts/{aid}/answer",
                    json={"question_id": "vendor", "answer": facts["target_vendor"].value.lower()}).json()
    exercise = r["exercise"]
    assert exercise["attempt"]["done"] is True
    assert len(exercise["frames"]) == exercise["frame_count"]
    assert exercise["attempt"]["known"] in (2, 3)
    # Points: 1 of 2 + (0 or 1) of 1 + 1 of 1 = 50% or 75%.
    assert exercise["attempt"]["score"] in (50, 75)

    # The flash card save route refuses pcap tries.
    assert client.put(f"/api/learn/attempts/{aid}", json={"answers": {}}).status_code == 409

    # Try again: a new capture.
    again = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    assert client.get(f"/api/learn/attempts/{again['id']}/capture.pcap").content != pcap.content
    mine = client.get("/api/learn/packs").json()[0]["mine"]
    assert mine["tries"] == 1 and mine["open_attempt_id"] == again["id"]

    # The teacher loads a new version: an open try says start again.
    auth_as(teacher)
    load_pack(client, pcap_zip({"test-arp": (pcap_meta(version="1.1.0"), arp_exercise())}), ["test-arp"])
    auth_as(alice)
    r = client.get(f"/api/learn/attempts/{again['id']}/exercise")
    assert r.status_code == 409 and "Start a new try" in r.json()["detail"]


def test_a_recipe_pack_plays_the_same_way(client, db, auth_as):
    """A pack with its own traffic (a recipe) loads, makes captures and scores like a scenario pack."""
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    auth_as(teacher)
    broken = http_login_exercise()
    broken["traffic"]["facts"]["password"]["field"] = "http.host"
    preview, r = load_pack(client, pcap_zip({"test-http": (pcap_meta("test-http"), http_login_exercise()),
                                             "broken-http": (pcap_meta("broken-http"), broken)}), ["test-http"])
    statuses = {p["key"]: p for p in preview["packs"]}
    assert statuses["test-http"]["status"] == "new"
    assert statuses["broken-http"]["status"] == "invalid"
    assert "is not in http.host" in str(statuses["broken-http"])
    pack_id = r.json()[0]["id"]

    auth_as(alice)
    attempt = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    aid = attempt["id"]
    assert db.get(LearnAttempt, aid).generator == "recipe@1"
    ex = client.get(f"/api/learn/attempts/{aid}/exercise").json()
    assert [q["kind"] for q in ex["questions"]] == ["text", "ip"]
    pcap = client.get(f"/api/learn/attempts/{aid}/capture.pcap").content
    assert len(read_pcap(pcap)) == ex["frame_count"]

    attempt_row = db.get(LearnAttempt, aid)
    pack = db.get(ContentPack, attempt_row.content_pack_id)
    facts = generate_for(scenario_for(pack.settings), None, attempt_row.seed).facts
    assert facts["password"].value.encode() in pcap
    r = client.post(f"/api/learn/attempts/{aid}/answer",
                    json={"question_id": "password", "answer": facts["password"].value}).json()
    assert r["right"] and r["exercise"]["questions"][0]["reveal"]["where"]["field"] == "urlencoded-form.value"
    r = client.post(f"/api/learn/attempts/{aid}/answer",
                    json={"question_id": "server-ip", "answer": facts["web_ip"].value}).json()
    assert r["exercise"]["attempt"]["done"] and r["exercise"]["attempt"]["score"] == 100
