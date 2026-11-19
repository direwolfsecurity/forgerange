# Answer matching and claim_spec validation (pure; no DB, no HTTP).
# Regex runs on RE2, so a student's input cannot trigger catastrophic
# backtracking in an instructor's pattern.

import time

import pytest

from app.services.anchor_play import (
    ClaimSpecError,
    answer_matches,
    validate_anchor_play_fields,
)


def _validate(claim_type="answer", spec=None, visibility="listed", reveal=None):
    return validate_anchor_play_fields(
        claim_type=claim_type, claim_spec=spec,
        visibility=visibility, reveal_reason=reveal,
    )


def test_exact_match_is_normalized():
    spec = _validate(spec={"accepted": ["Port 8443"]})
    assert answer_matches(spec, "port 8443")
    assert answer_matches(spec, "  PORT    8443 ")
    assert not answer_matches(spec, "port 844")


def test_normalization_can_be_narrowed():
    spec = _validate(spec={"accepted": ["Admin"], "normalize": ["trim"]})
    assert answer_matches(spec, "  Admin ")
    assert not answer_matches(spec, "admin")


def test_regex_is_a_full_match_and_honours_casefold():
    spec = _validate(spec={"mode": "regex", "accepted": [r"port (80|8080|8443)"]})
    assert answer_matches(spec, "PORT 8443")
    assert not answer_matches(spec, "port 8443 and more")
    assert not answer_matches(spec, "the port 8443")


def test_a_redos_pattern_cannot_hang():
    spec = _validate(spec={"mode": "regex", "accepted": [r"(a+)+$"]})
    started = time.monotonic()
    assert not answer_matches(spec, "a" * 400 + "b")
    assert time.monotonic() - started < 1.0


def test_oversized_input_never_matches():
    spec = _validate(spec={"accepted": ["x"]})
    assert not answer_matches(spec, "x" * 501)


@pytest.mark.parametrize(
    "spec",
    [
        {},
        {"accepted": []},
        {"accepted": [""]},
        {"accepted": "yes"},
        {"mode": "fuzzy", "accepted": ["x"]},
        {"accepted": ["x"], "normalize": ["rot13"]},
        {"mode": "regex", "accepted": ["(unclosed"]},
        {"mode": "regex", "accepted": [r"(a)\1"]},        # backreference
        {"mode": "regex", "accepted": [r"(?=a)a"]},       # lookahead
        {"mode": "regex", "accepted": ["a" * 201]},       # too long
    ],
)
def test_bad_answer_specs_are_refused(spec):
    with pytest.raises(ClaimSpecError):
        _validate(spec=spec)


def test_only_answer_anchors_take_a_spec():
    with pytest.raises(ClaimSpecError):
        _validate(claim_type="flag", spec={"accepted": ["x"]})
    assert _validate(claim_type="flag") == {}
    assert _validate(claim_type="observed") == {}


def test_hidden_rules():
    with pytest.raises(ClaimSpecError):  # hidden + answer
        _validate(spec={"accepted": ["x"]}, visibility="hidden_until_earned", reveal="why")
    with pytest.raises(ClaimSpecError):  # hidden needs a reason
        _validate(claim_type="flag", visibility="hidden_until_earned")
    with pytest.raises(ClaimSpecError):
        _validate(claim_type="flag", visibility="hidden_until_debrief", reveal="  ")
    assert _validate(claim_type="flag", visibility="hidden_until_earned", reveal="why") == {}
