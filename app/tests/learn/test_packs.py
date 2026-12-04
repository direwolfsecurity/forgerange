"""Reading a learn repo zip."""

import pytest

from app.services.learn.attempts import score
from app.services.learn.packs import ArchiveError, read_archive

from .helpers import PNG, cards, pack_meta, repo_zip


def test_good_pack_from_a_github_zip():
    data = repo_zip({"test-ports": (pack_meta(), cards(image=True))},
                    extra={"packs/flashcards/test-ports/images/net.png": PNG})
    [pack] = read_archive(data)
    assert pack.errors == []
    assert pack.key == "test-ports" and len(pack.items) == 3
    assert pack.images == {"images/net.png": PNG}


def test_old_flat_layout_still_loads():
    """Releases before packs/<type>/<id>/ kept packs in packs/<id>/: same keys, so progress carries on."""
    data = repo_zip({"test-ports": (pack_meta(), cards(image=True))}, kind_folder=None,
                    extra={"packs/test-ports/images/net.png": PNG})
    [pack] = read_archive(data)
    assert pack.errors == [] and pack.key == "test-ports" and pack.images == {"images/net.png": PNG}


def test_type_must_match_its_folder():
    [pack] = read_archive(repo_zip({"test-ports": (pack_meta(), cards())}, kind_folder="pcap"))
    assert any("is in packs/pcap/" in e for e in pack.errors)


def test_zip_without_a_top_folder():
    [pack] = read_archive(repo_zip({"test-ports": (pack_meta(), cards())}, prefix=""))
    assert pack.errors == []


def test_problems_are_listed():
    bad_cards = {"cards": [{"id": "x", "front": "<script>", "back": "b"}, {"id": "x", "front": "f", "back": "b"},
                           {"id": "y", "front": "f", "back": "b", "image": "images/a.svg", "image_alt": "a"}]}
    data = repo_zip({
        "wrong-folder": (pack_meta("other"), cards()),
        "bad-cards": (pack_meta("bad-cards", frameworks=["attack:T46"]), bad_cards),
        "fake-picture": (pack_meta("fake-picture"), cards(image=True)),
    }, extra={"packs/flashcards/fake-picture/images/net.png": b"<html>not a png</html>"})
    packs = {p.key: p for p in read_archive(data)}
    assert any("does not match the folder" in e for e in packs["wrong-folder"].errors)
    assert any("framework ID" in e for e in packs["bad-cards"].errors)
    errors = packs["bad-cards"].errors
    # The framework ID error stops the cards being read; fix it and see the rest.
    data = repo_zip({"bad-cards": (pack_meta("bad-cards"), bad_cards)})
    errors = read_archive(data)[0].errors
    assert any("HTML tag" in e for e in errors)
    assert any("used twice" in e for e in errors)
    assert any(".png, .jpg or .webp" in e for e in errors)
    assert any("not a real png" in e for e in packs["fake-picture"].errors)


def test_not_a_learn_zip():
    with pytest.raises(ArchiveError):
        read_archive(b"not a zip")
    import io
    import zipfile
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(ArchiveError):
        read_archive(buffer.getvalue())


def test_score():
    ids = ["a", "b", "c", "d"]
    partial = score({"a": "known", "b": "again", "zzz": "known", "c": "maybe"}, ids)
    assert partial["answers"] == {"a": "known", "b": "again"}
    assert (partial["seen"], partial["known"], partial["score"], partial["done"]) == (2, 1, 25, False)
    full = score({"a": "known", "b": "known", "c": "known", "d": "again"}, ids)
    assert (full["score"], full["done"]) == (75, True)


def credits(version="1.0.0", **extra):
    meta = {"publisher": "Test School", "authors": ["A. Teacher"], "license": "CC-BY-4.0", "released": "2026-11-01",
            "changes": [{"version": version, "date": "2026-11-01", "notes": "First release."}]}
    meta.update(extra)
    return meta


def test_publisher_and_release_are_read():
    [pack] = read_archive(repo_zip({"test-ports": (pack_meta(**credits()), cards())}))
    assert pack.errors == []
    assert pack.meta["publisher"] == "Test School" and pack.meta["changes"][0]["notes"] == "First release."


def test_bad_release_details():
    bad = credits(license="MIT", released="Dec 4", changes=[{"version": "0.9.0", "date": "2026-11-01", "notes": "x"}])
    [pack] = read_archive(repo_zip({"test-ports": (pack_meta(**bad), cards())}))
    assert any("license must be" in e for e in pack.errors)
    assert any("released must be a date" in e for e in pack.errors)
    assert any("changes must start with this version" in e for e in pack.errors)
    [pack] = read_archive(repo_zip({"test-ports": (pack_meta(**credits(changes=[{"version": "1.0.0"}])), cards())}))
    assert any("each entry in changes" in e for e in pack.errors)


def test_branches_are_offered_for_testing(monkeypatch):
    """Tags (newest first), main, then other branches, so a teacher can try
    packs from a branch before merging them."""
    from app.services.learn import library

    class Answer:
        def __init__(self, status, data):
            self.status_code, self._data = status, data

        def json(self):
            return self._data

    def fake_get(url):
        if url.endswith("/tags?per_page=100"):
            return Answer(200, [{"name": "v0.1.0"}, {"name": "v0.2.0"}])
        if url.endswith("/branches?per_page=100"):
            return Answer(200, [{"name": "main"}, {"name": "add-http-packs"}, {"name": "bad..name"}])
        raise AssertionError(url)

    monkeypatch.setattr(library, "_get", fake_get)
    refs = [r["ref"] for r in library.releases()]
    assert refs == ["tags/v0.2.0", "tags/v0.1.0", "heads/main", "heads/add-http-packs"]

    def no_branches(url):
        return Answer(200, [{"name": "v0.1.0"}]) if "/tags" in url else Answer(403, {})

    monkeypatch.setattr(library, "_get", no_branches)
    assert [r["ref"] for r in library.releases()] == ["tags/v0.1.0", "heads/main"]
