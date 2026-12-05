"""Content library -> student attempts -> teacher progress."""

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack, ContentPackFramework
from app.models.school_class import ClassMember, SchoolClass
from app.services.learn import library as learn_library

from .helpers import PNG, cards, make_org, make_user, pack_meta, repo_zip


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


@pytest.fixture(autouse=True)
def empty_library(db):
    """Start each test with no packs (rolled back after the test)."""
    db.query(ContentPack).delete()
    db.flush()


def upload(client, data):
    return client.post("/api/learn/library/upload", files={"file": ("learn-v0.1.0.zip", data, "application/zip")})


def load(client, preview, keys):
    return client.post("/api/learn/library/load", json={
        "token": preview["token"], "source": "upload", "source_ref": preview["source_ref"], "keys": keys})


def test_the_whole_loop(client, db, auth_as, tmp_path):
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    bob = make_user(db, RoleType.player, org)
    klass = SchoolClass(org_id=org.id, name="Period 3")
    db.add(klass)
    db.flush()
    db.add(ClassMember(class_id=klass.id, user_id=alice.id, role="student"))
    db.flush()

    # Teacher: preview, then load.
    auth_as(teacher)
    data = repo_zip({"test-ports": (pack_meta(), cards(image=True)),
                     "broken": (pack_meta("broken", version="nope"), cards())},
                    extra={"packs/flashcards/test-ports/images/net.png": PNG})
    r = upload(client, data)
    assert r.status_code == 200, r.text
    preview = r.json()
    status = {p["key"]: p["status"] for p in preview["packs"]}
    assert status == {"test-ports": "new", "broken": "invalid"}
    assert load(client, preview, ["broken"]).status_code == 422
    r = load(client, preview, ["test-ports"])
    assert r.status_code == 200, r.text
    pack_id = r.json()[0]["id"]
    assert (tmp_path / "uploads/learn/test-ports/1.0.0/images/net.png").read_bytes() == PNG
    refs = {f.ref for f in db.query(ContentPackFramework).filter_by(content_pack_id=pack_id)}
    assert refs == {"attack:T1046"}
    # The preview stays for a day (more packs can be loaded from it); a gone one is refused.
    assert load(client, preview, ["test-ports"]).status_code == 200
    for path in learn_library._work_dir().glob(f"{preview['token']}.*"):
        path.unlink()
    assert load(client, preview, ["test-ports"]).status_code == 409

    # Student: play it twice. Redo is always allowed.
    auth_as(alice)
    [listed] = client.get("/api/learn/packs").json()
    assert listed["mine"] == {"tries": 0, "best": None, "latest": None, "done": False, "open_attempt_id": None,
                              "open_seen": 0, "open_total": 0, "last_played_at": None}
    assert listed["added_at"] and listed["updated_at"]
    detail = client.get(f"/api/learn/packs/{pack_id}").json()
    assert detail["cards"][0]["image"] == "/uploads/learn/test-ports/1.0.0/images/net.png"

    first = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    r = client.put(f"/api/learn/attempts/{first['id']}", json={"answers": {"c1": "known"}})
    assert r.json()["seen"] == 1 and r.json()["done"] is False
    mine = client.get("/api/learn/packs").json()[0]["mine"]
    assert (mine["open_attempt_id"], mine["open_seen"], mine["open_total"]) == (first["id"], 1, 3)
    assert mine["last_played_at"] is not None
    r = client.put(f"/api/learn/attempts/{first['id']}", json={"answers": {"c2": "again", "c3": "known"}})
    assert (r.json()["score"], r.json()["done"]) == (67, True)
    assert client.put(f"/api/learn/attempts/{first['id']}", json={"answers": {}}).status_code == 409

    second = client.post(f"/api/learn/packs/{pack_id}/attempts").json()
    client.put(f"/api/learn/attempts/{second['id']}", json={"answers": {"c1": "again", "c2": "again", "c3": "known"}})
    mine = client.get("/api/learn/packs").json()[0]["mine"]
    assert mine | {"last_played_at": None} == {"tries": 2, "best": 67, "latest": 33, "done": True, "open_attempt_id": None,
                                              "open_seen": 0, "open_total": 0, "last_played_at": None}

    # Bob can't touch Alice's try.
    auth_as(bob)
    assert client.put(f"/api/learn/attempts/{first['id']}", json={"answers": {}}).status_code == 404

    # Teacher: progress for the class, and for the school.
    auth_as(teacher)
    r = client.get("/api/learn/progress", params={"class_id": str(klass.id)})
    body = r.json()
    assert [s["username"] for s in body["students"]] == [alice.username]
    assert body["students"][0]["cells"][0] | {"last_at": None} == {
        "pack_id": pack_id, "tries": 2, "started": True, "best": 67, "latest": 33, "done": True, "last_at": None}
    names = {s["username"] for s in client.get("/api/learn/progress").json()["students"]}
    assert {alice.username, bob.username} <= names and teacher.username not in names

    # Hide it: students lose it, progress stays. Show it again.
    assert client.put(f"/api/learn/library/{pack_id}", json={"active": False}).json()["attempts"] == 2
    auth_as(alice)
    assert client.get("/api/learn/packs").json() == []
    assert client.get(f"/api/learn/packs/{pack_id}").status_code == 404
    auth_as(teacher)
    client.put(f"/api/learn/library/{pack_id}", json={"active": True})

    # A newer version is an update; loading it keeps the attempts.
    new_cards = cards(4)
    r = upload(client, repo_zip({"test-ports": (pack_meta(version="1.1.0"), new_cards)}))
    [row] = r.json()["packs"]
    assert (row["status"], row["loaded_version"]) == ("update", "1.0.0")
    load(client, r.json(), ["test-ports"])
    assert db.get(ContentPack, pack_id).item_count == 4
    assert not (tmp_path / "uploads/learn/test-ports/1.0.0").exists()
    library = client.get("/api/learn/library").json()
    assert library["can_manage"] is True and library["packs"][0]["attempts"] == 2


def test_who_may_do_what(client, db, auth_as):
    org = make_org(db)
    auth_as(make_user(db, RoleType.player, org))
    data = repo_zip({"test-ports": (pack_meta(), cards())})
    assert upload(client, data).status_code == 403
    assert client.get("/api/learn/library").status_code == 403
    assert client.get("/api/learn/progress").status_code == 403
    assert client.get("/api/learn/packs").status_code == 200

    other = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    foreign = SchoolClass(org_id=other.id, name="Elsewhere")
    db.add(foreign)
    db.flush()
    auth_as(teacher)
    assert client.get("/api/learn/progress", params={"class_id": str(foreign.id)}).status_code == 404


def test_bad_upload(client, db, auth_as):
    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    r = upload(client, b"not a zip")
    assert r.status_code == 422 and "zip" in r.json()["detail"]
    r = client.post("/api/learn/library/check", json={"ref": "../../etc"})
    assert r.status_code == 422


def test_credits_and_change_notes(client, db, auth_as):
    """Who put a pack out and when reaches the library, the preview and the students."""
    org = make_org(db)
    teacher = make_user(db, RoleType.instructor, org)
    alice = make_user(db, RoleType.player, org)
    first = {"version": "1.0.0", "date": "2026-11-01", "notes": "First release."}
    meta = pack_meta(publisher="Test School", authors=["A. Teacher"], license="CC-BY-SA-4.0",
                     released="2026-11-01", changes=[first])

    auth_as(teacher)
    preview = upload(client, repo_zip({"test-ports": (meta, cards())})).json()
    [row] = preview["packs"]
    assert (row["status"], row["publisher"], row["released"]) == ("new", "Test School", "2026-11-01")
    assert row["changes"] == [first]
    [loaded] = load(client, preview, ["test-ports"]).json()
    assert (loaded["publisher"], loaded["license"], loaded["released"]) == ("Test School", "CC-BY-SA-4.0", "2026-11-01")

    # A new version: the preview shows only what changed since the loaded one.
    newer = {"version": "1.1.0", "date": "2026-11-20", "notes": "Five new cards."}
    meta2 = pack_meta(version="1.1.0", publisher="Test School", authors=["A. Teacher", "B. Helper"],
                      license="CC-BY-SA-4.0", released="2026-11-20", changes=[newer, first])
    preview = upload(client, repo_zip({"test-ports": (meta2, cards())})).json()
    assert preview["packs"][0]["status"] == "update" and preview["packs"][0]["changes"] == [newer]
    load(client, preview, ["test-ports"])

    auth_as(alice)
    [listed] = client.get("/api/learn/packs").json()
    assert (listed["publisher"], listed["authors"], listed["released"]) == ("Test School", ["A. Teacher", "B. Helper"], "2026-11-20")
    detail = client.get(f"/api/learn/packs/{listed['id']}").json()
    assert detail["changes"] == [newer, first]


def test_packs_without_credits_still_load(client, db, auth_as):
    org = make_org(db)
    auth_as(make_user(db, RoleType.instructor, org))
    preview = upload(client, repo_zip({"test-ports": (pack_meta(), cards())})).json()
    [loaded] = load(client, preview, ["test-ports"]).json()
    assert (loaded["publisher"], loaded["released"], loaded["license"]) == ("", None, "")
