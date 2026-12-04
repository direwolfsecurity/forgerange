"""Packet builder: load a pack -> try -> hint -> build -> reveal -> try again."""

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack, LearnAttempt
from app.services.learn.packets import builder as pb

from .helpers import handshake_builder, make_org, make_user, packets_meta, packets_zip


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


def try_of(db, attempt_id) -> pb.TryMade:
    attempt = db.get(LearnAttempt, attempt_id)
    pack = db.get(ContentPack, attempt.content_pack_id)
    return pb.make_try(pack.settings, pack.items, attempt.seed)


def right_build(puzzle: pb.PuzzleTry) -> dict:
    return {k: v for k, v in puzzle.answer.values.items() if k not in puzzle.show}


def test_the_whole_loop(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)

    auth_as(teacher)
    bad = handshake_builder()
    bad["puzzles"][0]["reply"]["fields"]["tcp.flags"] = "SYN, NOPE"
    preview, r = load_pack(client, packets_zip({"test-handshake": (packets_meta(), handshake_builder()),
                                                "bad-handshake": (packets_meta("bad-handshake"), bad)}),
                           ["test-handshake"])
    assert {p["key"]: p["status"] for p in preview["packs"]} == {"test-handshake": "new", "bad-handshake": "invalid"}
    assert r.status_code == 200, r.text
    pack_id = r.json()[0]["id"]
    assert r.json()[0]["type"] == "packets" and r.json()[0]["items"] == 2

    auth_as(alice)
    attempt = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    aid = attempt["id"]
    made = try_of(db, aid)
    syn_ack, pong = made.puzzles["syn-ack"], made.puzzles["pong"]

    out = client.get(f"/api/learn/attempts/{aid}/builder").json()
    assert out["intro"] == "Build the reply to each packet."
    assert {layer["key"] for layer in out["catalog"]["layers"]} >= {"eth", "arp", "ip", "tcp", "dns"}
    p1, p2 = out["puzzles"]
    assert p1["tries_left"] == 2 and p1["reveal"] is None and p1["hint"] is None
    assert p1["shown"] == {"eth.type": "IPv4 (0x0800)", "ip.proto": "TCP (6)"}
    assert p2["reply_layers"] is None                       # build_layers: no stack given away
    assert syn_ack.answer.values["tcp.seq"] not in str(out)  # never sent while open

    # Someone else's try is not Bob's to see or answer.
    auth_as(bob)
    assert client.get(f"/api/learn/attempts/{aid}/builder").status_code == 404
    auth_as(alice)

    # A box left empty is a 422 and uses no try.
    empty = {**right_build(syn_ack), "ip.dst": ""}
    r = client.post(f"/api/learn/attempts/{aid}/builder/answer", json={"puzzle_id": "syn-ack", "values": empty})
    assert r.status_code == 422 and "fill this box" in r.json()["detail"]

    # Wrong first try: the boxes are marked, the answer is not shown.
    wrong = {**right_build(syn_ack), "tcp.flags": "SYN"}
    r = client.post(f"/api/learn/attempts/{aid}/builder/answer", json={"puzzle_id": "syn-ack", "values": wrong})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["right"] is False and "1 box is not right" in body["message"]
    p1 = body["builder"]["puzzles"][0]
    assert p1["tries_left"] == 1 and p1["last"]["marks"]["tcp.flags"] is False and p1["reveal"] is None

    # Right on the second try: half points, then the reveal.
    r = client.post(f"/api/learn/attempts/{aid}/builder/answer",
                    json={"puzzle_id": "syn-ack", "values": right_build(syn_ack)})
    body = r.json()
    assert body["right"] is True and body["message"] == "Right, for half points."
    p1 = body["builder"]["puzzles"][0]
    assert p1["state"] == "right" and p1["earned"] == 1 and p1["reveal"]["any"] == ["tcp.seq"]
    assert p1["reveal"]["why"]["tcp.ack"] == "The next byte the server expects."
    r = client.post(f"/api/learn/attempts/{aid}/builder/answer",
                    json={"puzzle_id": "syn-ack", "values": right_build(syn_ack)})
    assert r.status_code == 409

    # Puzzle 2: hint is missing, so 404; build it with the wrong layers twice.
    assert client.post(f"/api/learn/attempts/{aid}/builder/hint", json={"puzzle_id": "pong"}).status_code == 404
    udp = {"udp.sport": "1", "udp.dport": "2", **{k: v for k, v in pong.answer.values.items()
                                                   if k.split(".")[0] in ("eth", "ip")}}
    for _ in range(2):
        r = client.post(f"/api/learn/attempts/{aid}/builder/answer",
                        json={"puzzle_id": "pong", "layers": ["eth", "ip", "udp"], "values": udp})
    body = r.json()
    assert body["right"] is False and body["builder"]["attempt"]["done"] is True
    assert body["builder"]["attempt"]["score"] == round(100 * 1 / 3)
    assert body["builder"]["puzzles"][1]["reply_layers"] == ["eth", "ip", "icmp"]

    # Try again: a new try, new values.
    again = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    assert try_of(db, again["id"]).puzzles["syn-ack"].answer.values != syn_ack.answer.values


def test_a_new_pack_version_ends_open_tries(client, db, auth_as):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    auth_as(teacher)
    _, r = load_pack(client, packets_zip({"test-handshake": (packets_meta(), handshake_builder())}),
                     ["test-handshake"])
    pack_id = r.json()[0]["id"]
    auth_as(alice)
    aid = client.post(f"/api/learn/packs/{pack_id}/attempts").json()["id"]
    auth_as(teacher)
    load_pack(client, packets_zip({"test-handshake": (packets_meta(version="1.1.0"), handshake_builder())}),
              ["test-handshake"])
    auth_as(alice)
    assert client.get(f"/api/learn/attempts/{aid}/builder").status_code == 409
