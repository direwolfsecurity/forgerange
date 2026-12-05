"""Content library sources: add a GitHub repo, load from it, and a pack id
from one repo is never replaced from another."""

import pytest

from app.config import settings
from app.models.enums import RoleType
from app.models.learn import ContentPack, LearnSource
from app.services.learn import library

from .helpers import cards, make_org, make_user, pack_meta, repo_zip


class Answer:
    def __init__(self, status, data=None, content=b""):
        self.status_code, self._data, self.content = status, data, content

    def json(self):
        return self._data


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGERANGE_WORK_DIR", str(tmp_path / "work"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "LEARN_REPO", "direwolfsecurity/learn")
    monkeypatch.setattr(settings, "LABS_REPO", "")  # these tests are about one built-in repo


@pytest.fixture(autouse=True)
def empty(db):
    db.query(ContentPack).delete()
    db.query(LearnSource).delete()
    db.flush()


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub: two repos with zips; a fork holds our pack and its own."""
    ours = repo_zip({"ports": (pack_meta("ports"), cards())})
    fork = repo_zip({"ports": (pack_meta("ports", "9.0.0"), cards()),
                     "http-basics": (pack_meta("http-basics"), cards(4))})
    zips = {"direwolfsecurity/learn": ours, "teacherb/learn": fork}

    def fake_get(url):
        if url == "https://api.github.com/repos/teacherb/learn":
            return Answer(200, {"full_name": "teacherb/learn", "private": False})
        if url == "https://api.github.com/repos/school/secret":
            return Answer(200, {"full_name": "school/secret", "private": True})
        if url.startswith("https://api.github.com/repos/") and url.count("/") == 5:
            return Answer(404, {})
        if url.endswith("/tags?per_page=100"):
            return Answer(200, [{"name": "v1.0.0"}])
        if url.endswith("/branches?per_page=100"):
            return Answer(200, [{"name": "main"}, {"name": "add-http-packs"}])
        for repo, data in zips.items():
            if url.startswith(f"https://codeload.github.com/{repo}/zip/refs/"):
                return Answer(200, content=data)
        raise AssertionError(url)

    monkeypatch.setattr(library, "_get", fake_get)


def check(client, ref, repo=None):
    body = {"ref": ref} | ({"repo": repo} if repo else {})
    r = client.post("/api/learn/library/check", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def load(client, preview, keys):
    return client.post("/api/learn/library/load", json={
        "token": preview["token"], "source": "github", "source_ref": preview["source_ref"], "keys": keys})


def test_add_load_and_remove_a_source(client, db, auth_as, github):
    teacher = make_user(db, RoleType.instructor, make_org(db))
    auth_as(teacher)
    assert [s["repo"] for s in client.get("/api/learn/library/sources").json()] == ["direwolfsecurity/learn"]

    # Typed any usual way; checked on GitHub.
    r = client.post("/api/learn/library/sources", json={"repo": "https://github.com/teacherb/learn.git"})
    assert r.status_code == 201 and r.json()["repo"] == "teacherb/learn"
    assert client.post("/api/learn/library/sources", json={"repo": "teacherb/learn"}).status_code == 409
    assert "no public repo" in client.post("/api/learn/library/sources", json={"repo": "nobody/here"}).json()["detail"]
    assert "private" in client.post("/api/learn/library/sources", json={"repo": "school/secret"}).json()["detail"]
    assert client.post("/api/learn/library/sources", json={"repo": "not a repo"}).status_code == 422
    sources = client.get("/api/learn/library").json()["sources"]
    assert [(s["repo"], s["default"]) for s in sources] == [("direwolfsecurity/learn", True), ("teacherb/learn", False)]

    # Each source lists its own releases and branches; unknown repos are refused.
    refs = [r["ref"] for r in client.get("/api/learn/library/releases", params={"repo": "teacherb/learn"}).json()]
    assert refs == ["tags/v1.0.0", "heads/main", "heads/add-http-packs"]
    assert client.get("/api/learn/library/releases", params={"repo": "evil/repo"}).status_code == 404
    assert client.post("/api/learn/library/check", json={"ref": "heads/main", "repo": "evil/repo"}).status_code == 404

    # Ours first, from the default repo.
    ours = check(client, "tags/v1.0.0")
    assert ours["source_ref"] == "direwolfsecurity/learn@tags/v1.0.0"
    assert load(client, ours, ["ports"]).status_code == 200

    # The fork holds our pack too (newer!), and its own pack.
    fork = check(client, "heads/add-http-packs", "teacherb/learn")
    status = {p["key"]: (p["status"], p["loaded_from"]) for p in fork["packs"]}
    assert status == {"ports": ("elsewhere", "direwolfsecurity/learn"), "http-basics": ("new", None)}
    r = load(client, fork, ["ports", "http-basics"])
    assert r.status_code == 409 and "ports (direwolfsecurity/learn)" in r.json()["detail"]
    assert load(client, fork, ["http-basics"]).status_code == 200
    rows = {p.pack_key: p for p in db.query(ContentPack)}
    assert rows["ports"].version == "1.0.0" and rows["http-basics"].source_ref == "teacherb/learn@heads/add-http-packs"
    assert library.origin(rows["http-basics"]) == "teacherb/learn"

    # A source can go; its packs and progress stay. The default can't go.
    assert client.delete("/api/learn/library/sources/teacherb/learn").status_code == 204
    assert db.query(ContentPack).filter_by(pack_key="http-basics").count() == 1
    assert client.delete("/api/learn/library/sources/direwolfsecurity/learn").status_code == 409
    assert client.delete("/api/learn/library/sources/teacherb/learn").status_code == 404


def test_older_rows_count_as_the_default_repo(client, db, auth_as, github):
    """Packs loaded before sources existed have source_ref "tags/..." only."""
    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    ours = check(client, "tags/v1.0.0")
    load(client, ours, ["ports"])
    row = db.query(ContentPack).filter_by(pack_key="ports").one()
    row.source_ref = "tags/v1.0.0"
    db.flush()
    assert library.origin(row) == "direwolfsecurity/learn"
    again = check(client, "heads/main")
    assert {p["key"]: p["status"] for p in again["packs"]} == {"ports": "same"}


def test_players_cant_manage_sources(client, db, auth_as, github):
    auth_as(make_user(db, RoleType.player, make_org(db)))
    assert client.post("/api/learn/library/sources", json={"repo": "teacherb/learn"}).status_code == 403
    assert client.delete("/api/learn/library/sources/teacherb/learn").status_code == 403


def test_check_latest_checks_every_repo(client, db, auth_as, github, monkeypatch):
    """One call checks the newest release of each repo; a repo GitHub won't
    answer for is reported without hiding the others."""
    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    assert client.post("/api/learn/library/sources", json={"repo": "teacherb/learn"}).status_code == 201
    load(client, check(client, "tags/v1.0.0"), ["ports"])

    r = client.post("/api/learn/library/check-latest")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["errors"] == []
    by_ref = {p["source_ref"]: {x["key"]: x["status"] for x in p["packs"]} for p in body["previews"]}
    assert by_ref == {
        "direwolfsecurity/learn@tags/v1.0.0": {"ports": "same"},
        "teacherb/learn@tags/v1.0.0": {"ports": "elsewhere", "http-basics": "new"},
    }

    # The fork is down: ours still comes back.
    real = library._get

    def fork_down(url):
        if "teacherb" in url:
            return Answer(503)
        return real(url)

    monkeypatch.setattr(library, "_get", fork_down)
    body = client.post("/api/learn/library/check-latest").json()
    assert [p["source_ref"] for p in body["previews"]] == ["direwolfsecurity/learn@tags/v1.0.0"]
    assert body["errors"] == [{"repo": "teacherb/learn", "detail": "GitHub answered 503 for teacherb/learn's releases."}]


def test_latest_ref_picks_the_highest_version(monkeypatch):
    tags = [{"name": "v1.9.0"}, {"name": "v1.10.0"}, {"name": "v1.2.0"}]
    monkeypatch.setattr(library, "_get", lambda url: Answer(200, tags))
    assert library.latest_ref("a/b") == "tags/v1.10.0"
    monkeypatch.setattr(library, "_get", lambda url: Answer(200, []))
    assert library.latest_ref("a/b") == "heads/main"


def test_old_preview_files_are_cleaned(client, db, auth_as, github):
    import os
    import time

    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    first = check(client, "tags/v1.0.0")
    old = library._work_dir() / f"{first['token']}.zip"
    stale = time.time() - library.PREVIEW_KEEP_SECONDS - 60
    os.utime(old, (stale, stale))
    second = check(client, "tags/v1.0.0")
    assert not old.exists()
    assert (library._work_dir() / f"{second['token']}.zip").exists()


def test_players_cant_check_latest(client, db, auth_as, github):
    auth_as(make_user(db, RoleType.player, make_org(db)))
    assert client.post("/api/learn/library/check-latest").status_code == 403


def test_one_check_can_load_twice(client, db, auth_as, github):
    """Loading some packs keeps the check, so the rest can be loaded later."""
    auth_as(make_user(db, RoleType.instructor, make_org(db)))
    assert client.post("/api/learn/library/sources", json={"repo": "teacherb/learn"}).status_code == 201
    fork = check(client, "tags/v1.0.0", "teacherb/learn")
    assert load(client, fork, ["http-basics"]).status_code == 200
    assert load(client, fork, ["ports"]).status_code == 200
    assert db.query(ContentPack).count() == 2


def test_labs_repo_is_a_second_built_in_source(client, monkeypatch):
    """Practice labs come from the labs repo: listed after learn, and it can't be removed."""
    monkeypatch.setattr(settings, "LABS_REPO", "direwolfsecurity/labs")
    sources = client.get("/api/learn/library").json()["sources"]
    assert [(s["repo"], s["default"]) for s in sources] == [
        ("direwolfsecurity/learn", True), ("direwolfsecurity/labs", True)]
    assert client.delete("/api/learn/library/sources/direwolfsecurity/labs").status_code == 409
