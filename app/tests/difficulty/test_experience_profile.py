# The experience-profile descriptor: one JSON file per experience that, given a
# perspective and a Dreyfus level, resolves to the exact framing to deploy
# (instruction level, environment complexity, transforms, instruction text).
# Pure: no DB, no network, no provisioning. The transform ENGINE is a later
# piece; this proves the descriptor is valid and that resolution is
# deterministic and auditable.

import copy
import json
from pathlib import Path

import pytest

from app.services.experience_profile import (
    DescriptorError,
    LEVELS,
    load_json,
    render_instruction,
    resolve,
    validate_profile,
    validate_scales,
)
from app.services.skill_evaluator import DREYFUS_ORDER

ROOT = Path(__file__).resolve().parents[3]  # repo root
SCALES_PATH = ROOT / "config" / "difficulty" / "scales.json"
PROFILE_PATH = ROOT / "config" / "experiences" / "network_service_identification" / "profile.json"


@pytest.fixture
def scales():
    return load_json(SCALES_PATH)


@pytest.fixture
def profile():
    return load_json(PROFILE_PATH)


# --- the shipped files are valid -------------------------------------------------

def test_levels_match_the_database_vocabulary():
    assert list(LEVELS) == list(DREYFUS_ORDER)  # a drift here would break awards


def test_shipped_scales_and_profile_validate(scales, profile):
    validate_scales(scales)
    validate_profile(profile, scales)


def test_every_scale_step_has_a_written_definition(scales):
    for axis in ("instruction", "environment"):
        steps = scales["axes"][axis]["steps"]
        assert sorted(steps) == ["1", "2", "3", "4", "5"]
        assert all(steps[k]["definition"].strip() for k in steps)


def test_each_level_is_one_point_on_the_two_scales(scales):
    got = {lvl: tuple(scales["levels"][lvl]) for lvl in LEVELS}
    assert got == {"novice": (1, 1), "advanced_beginner": (2, 2), "competent": (3, 3),
                   "proficient": (4, 4), "expert": (5, 5)}


# --- resolution ----------------------------------------------------------------------

def test_novice_resolves_to_step_one_on_both_axes(scales, profile):
    r = resolve(profile, scales, perspective="offensive", level="novice")
    assert (r["level"], r["instruction_level"], r["environment_level"]) == ("novice", 1, 1)
    assert r["perspective"] == "offensive"
    assert r["skill"] == profile["skill"]


def test_environment_steps_accumulate_and_keep_their_order(scales, profile):
    one = resolve(profile, scales, perspective="offensive", level="novice")["transforms"]
    three = resolve(profile, scales, perspective="offensive", level="competent")["transforms"]
    five = resolve(profile, scales, perspective="offensive", level="expert")["transforms"]
    assert three[: len(one)] == one and len(three) > len(one)
    assert five[: len(three)] == three and len(five) > len(three)  # later ops override earlier


def test_instructions_do_not_accumulate_each_level_has_its_own_text(scales, profile):
    novice = resolve(profile, scales, perspective="offensive", level="novice")["instruction"]
    expert = resolve(profile, scales, perspective="offensive", level="expert")["instruction"]
    assert novice["text"] != expert["text"]
    assert "{target_ip}" in novice["text"]  # novice is told exactly where to look


def test_the_resolved_framing_carries_the_definitions_it_came_from(scales, profile):
    r = resolve(profile, scales, perspective="offensive", level="proficient")
    assert r["instruction_definition"] == scales["axes"]["instruction"]["steps"]["4"]["definition"]
    assert r["environment_definition"] == scales["axes"]["environment"]["steps"]["4"]["definition"]
    assert r["scales_version"] == scales["version"] and r["profile_version"] == profile["version"]


def test_resolution_is_deterministic_and_hash_changes_with_content(scales, profile):
    a = resolve(profile, scales, perspective="offensive", level="competent")
    b = resolve(profile, scales, perspective="offensive", level="competent")
    assert a == b and a["descriptor_hash"] == b["descriptor_hash"]

    other = resolve(profile, scales, perspective="offensive", level="proficient")
    assert other["descriptor_hash"] != a["descriptor_hash"]

    edited = copy.deepcopy(profile)
    edited["environment_steps"]["3"][0]["count"] += 1
    assert resolve(edited, scales, perspective="offensive", level="competent")["descriptor_hash"] != a["descriptor_hash"]


def test_resolve_does_not_mutate_its_inputs(scales, profile):
    s0, p0 = copy.deepcopy(scales), copy.deepcopy(profile)
    resolve(profile, scales, perspective="offensive", level="expert")
    assert scales == s0 and profile == p0


def test_all_five_levels_resolve(scales, profile):
    for lvl in LEVELS:
        assert resolve(profile, scales, perspective="offensive", level=lvl)["level"] == lvl


# --- refusals -------------------------------------------------------------------------

def test_an_unsupported_perspective_is_refused_and_names_the_supported_ones(scales, profile):
    with pytest.raises(DescriptorError, match="offensive"):
        resolve(profile, scales, perspective="defensive", level="novice")


def test_an_unknown_or_unsupported_level_is_refused(scales, profile):
    with pytest.raises(DescriptorError, match="level"):
        resolve(profile, scales, perspective="offensive", level="legendary")
    narrow = copy.deepcopy(profile)
    narrow["levels"] = ["novice"]
    with pytest.raises(DescriptorError, match="does not offer"):
        resolve(narrow, scales, perspective="offensive", level="expert")


def test_a_perspective_that_needs_a_driver_is_refused_until_drivers_exist(scales, profile):
    p = copy.deepcopy(profile)
    p["perspectives"]["defensive"] = {"driver": "scan-adversary"}
    p["instructions"]["defensive"] = p["instructions"]["offensive"]
    with pytest.raises(DescriptorError, match="driver"):
        validate_profile(p, scales)


# --- validation catches bad descriptors -----------------------------------------------

@pytest.mark.parametrize(
    "mutate, match",
    [
        (lambda p: p["environment_steps"]["2"].append({"op": "teleport"}), "unknown transform"),
        (lambda p: p["environment_steps"]["2"].append({"op": "service_port", "target": "target-01"}), "port"),
        (lambda p: p["environment_steps"]["2"].append({"op": "service_port", "target": "nope", "port": 1}), "target"),
        (lambda p: p["environment_steps"]["2"].append({"op": "service_port", "target": "target-01", "port": 1, "x": 1}), "unexpected"),
        (lambda p: p["environment_steps"].pop("3"), "environment step 3"),
        (lambda p: p["instructions"]["offensive"].pop("2"), "instruction step 2"),
        (lambda p: p["instructions"]["offensive"]["1"].update(text="Go to {made_up}"), "made_up"),
        (lambda p: p.update(levels=["novice", "mystery"]), "mystery"),
        (lambda p: p["perspectives"].pop("offensive"), "perspective"),
    ],
)
def test_invalid_profiles_are_rejected(scales, profile, mutate, match):
    bad = copy.deepcopy(profile)
    mutate(bad)
    with pytest.raises(DescriptorError, match=match):
        validate_profile(bad, scales)


def test_scales_must_define_all_five_steps_and_levels(scales):
    bad = copy.deepcopy(scales)
    bad["axes"]["instruction"]["steps"].pop("5")
    with pytest.raises(DescriptorError, match="step"):
        validate_scales(bad)
    bad = copy.deepcopy(scales)
    bad["levels"]["expert"] = [5, 9]
    with pytest.raises(DescriptorError, match="level"):
        validate_scales(bad)


# --- rendering ---------------------------------------------------------------------------

def test_instruction_text_renders_with_the_deployed_values(scales, profile):
    r = resolve(profile, scales, perspective="offensive", level="novice")
    text = render_instruction(r["instruction"], {"target_ip": "10.13.13.50", "network_cidr": "10.13.13.0/24"})
    assert "10.13.13.50" in text and "{" not in text


def test_a_missing_variable_is_an_error_not_a_silent_blank(scales, profile):
    r = resolve(profile, scales, perspective="offensive", level="novice")
    with pytest.raises(DescriptorError, match="target_ip"):
        render_instruction(r["instruction"], {})


# --- firewall transform: no special cases --------------------------------------------

@pytest.mark.parametrize(
    "op, match",
    [
        ({"op": "firewall", "rules": [], "extra": 1}, "unexpected"),
        ({"op": "firewall", "rules": ["drop all"]}, "rule"),
        ({"op": "firewall", "rules": [{"action": "maybe", "proto": "tcp"}]}, "action"),
        ({"op": "firewall", "rules": [{"action": "drop"}]}, "proto"),
    ],
)
def test_firewall_transforms_are_validated_like_the_rest(scales, profile, op, match):
    bad = copy.deepcopy(profile)
    bad["environment_steps"]["4"].append(op)
    with pytest.raises(DescriptorError, match=match):
        validate_profile(bad, scales)


# --- the target must stay reachable at every level -------------------------------------------

def test_every_shipped_level_keeps_the_target_reachable(scales, profile):
    # Resolving validates reachability: a firewall must not block the final service port.
    for lvl in LEVELS:
        resolve(profile, scales, perspective="offensive", level=lvl)


def test_a_firewall_that_blocks_the_final_service_port_is_refused(scales, profile):
    bad = copy.deepcopy(profile)
    bad["environment_steps"]["5"] = [
        {"op": "service_port", "target": "target-01", "port": 64322},  # firewall (step 4) allows only 2222
    ]
    with pytest.raises(DescriptorError, match="64322"):
        resolve(bad, scales, perspective="offensive", level="expert")


def test_a_later_firewall_replaces_an_earlier_one(scales, profile):
    ok = copy.deepcopy(profile)
    ok["environment_steps"]["5"] = [
        {"op": "service_port", "target": "target-01", "port": 64322},
        {"op": "firewall", "rules": [{"action": "drop", "proto": "tcp", "except_ports": [64322]}]},
    ]
    assert resolve(ok, scales, perspective="offensive", level="expert")["level"] == "expert"


def test_a_target_with_no_firewall_is_always_reachable(scales, profile):
    ok = copy.deepcopy(profile)
    ok["environment_steps"]["4"] = []  # no firewall at all
    ok["environment_steps"]["5"] = [{"op": "service_port", "target": "target-01", "port": 64322}]
    assert resolve(ok, scales, perspective="offensive", level="expert")["level"] == "expert"


# --- conventions the runtime depends on ----------------------------------------------------------

def test_base_target_ids_must_be_target_nn_in_order(scales, profile):
    # The runtime names target clones by index (…-target-01, -02), so the ids must
    # line up or the engine could apply a transform to the wrong VM.
    bad = copy.deepcopy(profile)
    bad["base"]["targets"][0]["id"] = "web"
    with pytest.raises(DescriptorError, match="target-01"):
        validate_profile(bad, scales)

    gap = copy.deepcopy(profile)
    gap["base"]["targets"].append({"id": "target-03", "profile": "ssh_2222"})
    with pytest.raises(DescriptorError, match="target-02"):
        validate_profile(gap, scales)
