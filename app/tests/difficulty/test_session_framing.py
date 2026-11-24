# Choosing the framing a session runs at: assigned by the instructor, or chosen
# by the player; then resolved through the experience-profile descriptor. Pure:
# no DB. (The recording of it on the session is in tests/anchors.)

from pathlib import Path
from uuid import uuid4

import pytest

from app.services.experience_profile import DescriptorError, load_json
from app.services.session_framing import (
    Assignment,
    FramingConflict,
    award_context,
    choose_framing,
    eligible_levels,
    load_descriptors,
)

ROOT = Path(__file__).resolve().parents[3]
KEY = "network_service_identification"


@pytest.fixture
def descriptors():
    return load_descriptors(KEY)


def _choose(d, **kw):
    profile, scales = d
    return choose_framing(profile, scales, **kw)


# --- defaults and player choice -------------------------------------------------

def test_with_no_choice_a_player_gets_offensive_novice(descriptors):
    c = _choose(descriptors, assignment=None, perspective=None, level=None)
    assert (c.perspective, c.level, c.source, c.assigned_by) == ("offensive", "novice", "chosen", None)
    assert c.snapshot["instruction_level"] == 1 and c.snapshot["environment_level"] == 1


def test_a_player_can_choose_their_level(descriptors):
    c = _choose(descriptors, assignment=None, perspective="offensive", level="expert")
    assert (c.level, c.source) == ("expert", "chosen")
    assert (c.snapshot["instruction_level"], c.snapshot["environment_level"]) == (5, 5)


def test_an_unsupported_choice_is_a_descriptor_error(descriptors):
    with pytest.raises(DescriptorError, match="perspective"):
        _choose(descriptors, assignment=None, perspective="defensive", level=None)
    with pytest.raises(DescriptorError, match="level"):
        _choose(descriptors, assignment=None, perspective=None, level="legendary")


# --- instructor assignment ------------------------------------------------------------

def test_an_assignment_wins_and_is_recorded_as_assigned_by_whom(descriptors):
    boss = uuid4()
    a = Assignment(perspective="offensive", level="proficient", assigned_by=boss)
    c = _choose(descriptors, assignment=a, perspective=None, level=None)
    assert (c.perspective, c.level, c.source, c.assigned_by) == ("offensive", "proficient", "assigned", boss)


def test_a_request_that_disagrees_with_the_assignment_is_a_conflict(descriptors):
    a = Assignment(perspective=None, level="expert", assigned_by=uuid4())
    with pytest.raises(FramingConflict, match="level"):
        _choose(descriptors, assignment=a, perspective=None, level="novice")


def test_a_request_that_matches_the_assignment_is_fine(descriptors):
    a = Assignment(perspective=None, level="expert", assigned_by=uuid4())
    assert _choose(descriptors, assignment=a, perspective=None, level="expert").level == "expert"


def test_a_partial_assignment_leaves_the_other_field_to_the_player(descriptors):
    a = Assignment(perspective=None, level="competent", assigned_by=uuid4())
    c = _choose(descriptors, assignment=a, perspective="offensive", level=None)
    assert (c.perspective, c.level, c.source) == ("offensive", "competent", "assigned")


def test_an_empty_assignment_changes_nothing(descriptors):
    a = Assignment(perspective=None, level=None, assigned_by=None)
    assert _choose(descriptors, assignment=a, perspective=None, level="advanced_beginner").source == "chosen"


# --- loading descriptors by key -------------------------------------------------------

def test_descriptors_load_and_validate_for_a_real_key():
    profile, scales = load_descriptors(KEY)
    assert profile["experience_key"] == KEY and scales["version"]


@pytest.mark.parametrize("bad", ["../x", "a/b", "A B", "", "net..work"])
def test_a_key_cannot_escape_the_config_directory(bad):
    with pytest.raises(DescriptorError, match="profile"):
        load_descriptors(bad)


def test_an_unknown_key_is_an_error():
    with pytest.raises(DescriptorError, match="no profile"):
        load_descriptors("does_not_exist")


# --- what an award freezes -----------------------------------------------------------------

def test_the_award_context_carries_the_level_and_where_it_came_from(descriptors):
    snap = _choose(descriptors, assignment=None, perspective=None, level="competent").snapshot
    sid = uuid4()
    ctx = award_context(sid, snap)
    assert ctx == {
        "session_id": str(sid), "level": "competent", "instruction_level": 3,
        "environment_level": 3, "perspective": "offensive",
        "descriptor_hash": snap["descriptor_hash"],
    }


# --- which skill levels an award can earn ----------------------------------------------------

def test_without_a_recorded_framing_only_novice_is_earnable():
    assert eligible_levels(None, {"novice", "expert"}) == ["novice"]
    assert eligible_levels("not-a-level", {"expert"}) == ["novice"]  # unreadable: safest default


def test_playing_at_a_level_earns_that_level_and_those_below_it():
    required = {"novice", "competent", "expert"}
    assert eligible_levels("competent", required) == ["novice", "competent"]
    assert eligible_levels("expert", required) == ["novice", "competent", "expert"]


def test_only_levels_the_anchor_declares_are_earnable():
    assert eligible_levels("expert", {"competent"}) == ["competent"]
    assert eligible_levels("novice", {"expert"}) == []  # played below the only declared level


def test_a_profiles_experience_key_must_match_its_folder(tmp_path):
    import json
    import shutil

    from app.services.session_framing import CONFIG_ROOT

    root = tmp_path / "config"
    (root / "difficulty").mkdir(parents=True)
    shutil.copy(CONFIG_ROOT / "difficulty" / "scales.json", root / "difficulty" / "scales.json")
    folder = root / "experiences" / "renamed_folder"
    folder.mkdir(parents=True)
    profile = json.loads((CONFIG_ROOT / "experiences" / KEY / "profile.json").read_text())
    (folder / "profile.json").write_text(json.dumps(profile))  # still says experience_key = KEY

    with pytest.raises(DescriptorError, match="experience_key"):
        load_descriptors("renamed_folder", config_root=root)
