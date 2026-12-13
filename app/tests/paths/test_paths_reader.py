"""Reading paths out of a learn repo zip, and the student view of a guide."""

import json

import pytest

from app.services.paths.docs import for_students
from app.services.paths.reader import PathArchiveError, read_paths

from .helpers import learn_zip, path_files, path_meta


def test_reads_a_good_path():
    [path] = read_paths(learn_zip({"test-ladder": path_files()}))
    assert path.errors == []
    assert [s["id"] for s in path.steps] == ["tier-1", "tier-2"]
    assert path.steps[0]["learn"] == ["test-ports"]
    assert path.steps[1]["learn"] == [] and path.steps[1]["phase"] == ""
    assert set(path.docs) == {"README.md", "tier-01.md", "tier-02.md", "checks.md", "red.md"}
    assert path.guides[1]["audience"] == "teachers"


def test_a_zip_without_paths_has_none():
    assert read_paths(learn_zip({})) == []


def test_not_a_zip():
    with pytest.raises(PathArchiveError):
        read_paths(b"nope")


def test_a_folder_without_path_json_is_skipped():
    assert read_paths(learn_zip({"notes": {"README.md": "# notes"}})) == []


@pytest.mark.parametrize("change, expected", [
    ({"id": "other"}, "does not match the folder"),
    ({"schema": 2}, "schema must be 1"),
    ({"unit": "class"}, "unit must be team or student"),
    ({"version": "1.0"}, "version must look like 1.0.0"),
    ({"steps": []}, "steps must be a list"),
    ({"extra": 1}, "unknown fields"),
    ({"license": "MIT"}, "license must be one of"),
])
def test_bad_fields(change, expected):
    meta = path_meta(**change)
    [path] = read_paths(learn_zip({"test-ladder": path_files(meta)}))
    assert any(expected in e for e in path.errors), path.errors


def test_missing_doc_and_twice_used_id():
    meta = path_meta()
    meta["steps"][1]["doc"] = "nope.md"
    meta["guides"][0]["id"] = "tier-1"
    [path] = read_paths(learn_zip({"test-ladder": path_files(meta)}))
    assert any("nope.md is not in the path's folder" in e for e in path.errors)
    assert any("'tier-1' is used twice" in e for e in path.errors)


def test_bad_refs():
    meta = path_meta()
    meta["steps"][0]["learn"] = ["Not A Slug"]
    [path] = read_paths(learn_zip({"test-ladder": path_files(meta)}))
    assert any("is not a pack id" in e for e in path.errors)


def test_doc_name_must_stay_in_the_folder():
    meta = path_meta()
    meta["steps"][0]["doc"] = "../secret.md"
    [path] = read_paths(learn_zip({"test-ladder": path_files(meta)}))
    assert any("doc must be a .md file name" in e for e in path.errors)


def test_unreadable_json():
    files = path_files()
    files["path.json"] = "{"
    [path] = read_paths(learn_zip({"test-ladder": files}))
    assert path.errors == ["paths/test-ladder/path.json: not readable JSON"]


def test_for_students_drops_instructor_notes_only():
    text = for_students("# T\n\n## Build\n\nDo it.\n\n## Instructor notes\n\n- secret\n\n### more secret\n\n## Check\n\nok\n")
    assert "secret" not in text
    assert "## Build" in text and "## Check" in text and "ok" in text


def test_for_students_ignores_headings_in_code():
    text = for_students("# T\n\n```\n## Instructor notes\n```\n\nafter\n")
    assert "## Instructor notes" in text and "after" in text


def test_for_students_notes_at_the_end():
    assert for_students("# T\n\nA\n\n## Instructor notes\n\nB\n") == "# T\n\nA\n"
