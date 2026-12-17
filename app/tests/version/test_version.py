"""The version footer's source: GET /api/version and reading the commit
straight from .git (loose ref, packed ref, detached HEAD)."""

from app.services import version


def _repo(tmp_path, head):
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text(head)
    return git


def test_loose_ref(tmp_path):
    git = _repo(tmp_path, "ref: refs/heads/main\n")
    (git / "refs" / "heads" / "main").write_text("a" * 40 + "\n")
    assert version._commit(tmp_path) == "a" * 40
    assert version._branch(tmp_path) == "main"


def test_packed_ref(tmp_path):
    git = _repo(tmp_path, "ref: refs/heads/main\n")
    (git / "packed-refs").write_text("# pack-refs with: peeled\n" + "b" * 40 + " refs/heads/main\n")
    assert version._commit(tmp_path) == "b" * 40


def test_detached_head_and_no_git(tmp_path):
    _repo(tmp_path, "c" * 40 + "\n")
    assert version._commit(tmp_path) == "c" * 40
    assert version._commit(tmp_path / "nowhere") is None


def test_route_answers(client):
    body = client.get("/api/version").json()
    assert set(body) >= {"version", "commit", "short", "branch", "started_at"}
    assert body["version"] == (version.ROOT / "VERSION").read_text().strip()
