# The lab renderer: one lab in git becomes one copy per student, with the
# wording for their instruction step and their own values, files and flags.

import copy
import json

import pytest

from app.services.lab_render import (
    Lab,
    LabError,
    fill,
    load_lab,
    render,
    render_example,
    select_step,
    step_for_level,
    validate_lab,
)
from app.services.lab_seed import SeedKey

from .helpers import EXAMPLE_LAB, SCALES, SECRET

CONTEXT = {"class_list": {"seat": "S-03", "seat_ip": "192.168.103.100"}}


@pytest.fixture
def lab():
    return load_lab(EXAMPLE_LAB)


def key(participant="jsmith"):
    return SeedKey(event="lab4", participant=participant, lab_key="pcap_basic_auth")


def small_lab(markdown, variables=None, **extra):
    descriptor = {
        "schema_version": "1.0", "object_type": "lab", "lab_key": "tiny",
        "version": "1", "title": "Tiny",
        "variables": variables if variables is not None else {
            "target_ip": {"source": "session", "example": "192.0.2.5"},
            "port": {"source": "generated", "kind": "port", "min": 2000, "max": 2999},
        },
    }
    descriptor.update(extra)
    return Lab(descriptor=descriptor, markdown=markdown)


# ---------------------------------------------------------------- steps

STEPPED = "Intro {target_ip}\n:::step 1-2\nRun `nmap -sT {target_ip} -p {port}`\n:::\n:::step 3-5\nFind the web server.\n:::\nEnd\n"


def test_step_one_gets_the_exact_command():
    out = select_step(STEPPED, 1)
    assert "nmap -sT {target_ip} -p {port}" in out
    assert "Find the web server" not in out
    assert out.startswith("Intro") and out.endswith("End\n")
    assert ":::" not in out


def test_step_five_gets_the_goal_only():
    out = select_step(STEPPED, 5)
    assert "nmap" not in out
    assert "Find the web server." in out


def test_level_maps_to_instruction_step():
    scales = json.loads(SCALES.read_text())
    assert step_for_level("novice", scales) == 1
    assert step_for_level("expert", scales) == 5
    with pytest.raises(LabError):
        step_for_level("wizard", scales)


@pytest.mark.parametrize("markdown", [
    ":::step 1\nopen\n",                    # never closed
    ":::\n",                                # close with nothing open
    ":::step 1\n:::step 2\n:::\n:::\n",     # nested
    ":::step 4-2\nx\n:::\n",                # backwards
])
def test_bad_step_blocks_refused(markdown):
    with pytest.raises(LabError):
        validate_lab(small_lab(markdown))


# ---------------------------------------------------------------- placeholders

def test_fill_and_literal_braces():
    assert fill("awk '{{print $1}}' {ip}", {"ip": "10.0.0.1"}) == "awk '{print $1}' 10.0.0.1"


def test_missing_value_is_an_error_never_a_blank():
    with pytest.raises(LabError):
        fill("scan {target_ip}", {})


def test_undeclared_placeholder_refused():
    with pytest.raises(LabError, match="does not declare"):
        validate_lab(small_lab("scan {nope}\n"))


def test_handout_may_not_show_a_flag():
    lab = small_lab("Your flag is {flag_x}\n", flags={"x": {}})
    with pytest.raises(LabError, match="must not show a flag"):
        validate_lab(lab)


def test_context_variable_needs_an_example():
    with pytest.raises(LabError, match="example"):
        validate_lab(small_lab("x\n", variables={"seat": {"source": "class_list"}}))


@pytest.mark.parametrize("bad_files", [
    {"../evil.pcap": {"generator": "http_basic_login"}},
    {"cap.pcap": {"generator": "run_shell"}},
    {"cap.pcap": {"generator": "http_basic_login", "args": {"client_ip": "{nope}"}}},
])
def test_bad_files_refused(bad_files):
    with pytest.raises(LabError):
        validate_lab(small_lab("x\n", files=bad_files))


def test_unknown_top_level_key_refused():
    with pytest.raises(LabError, match="unknown keys"):
        validate_lab(small_lab("x\n", answers={}))


# ---------------------------------------------------------------- render

def test_render_is_personal_and_repeatable(lab):
    first = render(lab, 1, key(), SECRET, CONTEXT)
    again = render(lab, 1, key(), SECRET, CONTEXT)
    other = render(lab, 1, key("akoval"), SECRET, {"class_list": {"seat": "S-04", "seat_ip": "192.168.104.100"}})

    assert first.files == again.files and first.answer_key == again.answer_key
    assert first.files["capture.pcap"] != other.files["capture.pcap"]
    assert first.answer_key["flags"] != other.answer_key["flags"]
    assert "S-03" in first.handout and "192.168.103.100" in first.handout
    assert "{" not in first.handout.replace("{{", "")


def test_flag_is_inside_the_capture_and_not_the_handout(lab):
    out = render(lab, 1, key(), SECRET, CONTEXT)
    flag = out.answer_key["flags"]["intranet"]
    assert flag.encode() in out.files["capture.pcap"]
    assert flag not in out.handout


def test_students_own_address_is_in_the_capture(lab):
    out = render(lab, 1, key(), SECRET, CONTEXT)
    assert bytes([192, 168, 103, 100]) in out.files["capture.pcap"]


def test_answer_key_records_what_was_rendered(lab):
    out = render(lab, 3, key(), SECRET, CONTEXT)
    ak = out.answer_key
    assert ak["instruction_step"] == 3
    assert ak["content_hash"] == lab.content_hash()
    assert set(ak["file_answers"]["capture.pcap"]) >= {"username", "password", "server_ip", "server_host"}


def test_missing_class_list_value_is_an_error(lab):
    with pytest.raises(LabError, match="seat_ip"):
        render(lab, 1, key(), SECRET, {"class_list": {"seat": "S-03"}})


def test_seed_for_another_lab_refused(lab):
    with pytest.raises(LabError):
        render(lab, 1, SeedKey(event="lab4", participant="jsmith", lab_key="other"), SECRET, CONTEXT)


def test_generated_values_stay_in_range():
    lab = small_lab("p {port}\n")
    for who in ("a", "b", "c", "d"):
        out = render(lab, 1, SeedKey(event="e", participant=who, lab_key="tiny"), SECRET,
                     {"session": {"target_ip": "10.0.0.1"}})
        assert 2000 <= int(out.answer_key["values"]["port"]) <= 2999


def test_lab_edit_does_not_change_flags(lab):
    edited = Lab(descriptor=copy.deepcopy(lab.descriptor), markdown=lab.markdown + "\nTypo fixed.\n")
    edited.descriptor["version"] = "2026-11-30.2"
    a = render(lab, 1, key(), SECRET, CONTEXT).answer_key
    b = render(edited, 1, key(), SECRET, CONTEXT).answer_key
    assert a["flags"] == b["flags"]
    assert a["content_hash"] != b["content_hash"]


def test_example_copy_uses_example_values(lab):
    out = render_example(lab, 2)
    assert "S-01" in out.handout and "192.0.2.101" in out.handout
    assert out.files["capture.pcap"] == render_example(lab, 2).files["capture.pcap"]
