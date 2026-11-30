# Per-student seeds and flags: same student, same answers; other students differ;
# a pasted flag is traced to its owner.

import pytest

from app.services.lab_seed import (
    SeedError,
    SeedKey,
    flag_matches,
    make_flag,
    rng_for,
    whose_flag,
)

from .helpers import SECRET


def key(participant="jsmith", event="lab4", lab="pcap_basic_auth"):
    return SeedKey(event=event, participant=participant, lab_key=lab)


def test_same_student_same_flag():
    assert make_flag(SECRET, key(), "intranet") == make_flag(SECRET, key(), "intranet")


def test_flag_shape():
    flag = make_flag(SECRET, key(), "intranet")
    assert flag.startswith("FLAG{") and flag.endswith("}") and len(flag) == 22


def test_flag_differs_by_student_event_lab_name_and_secret():
    base = make_flag(SECRET, key(), "intranet")
    assert make_flag(SECRET, key(participant="akoval"), "intranet") != base
    assert make_flag(SECRET, key(event="lab5"), "intranet") != base
    assert make_flag(SECRET, key(lab="other_lab"), "intranet") != base
    assert make_flag(SECRET, key(), "other") != base
    assert make_flag(b"another-secret-0123456", key(), "intranet") != base


def test_flag_matches_ignores_surrounding_spaces_only():
    flag = make_flag(SECRET, key(), "intranet")
    assert flag_matches(SECRET, key(), "intranet", "  " + flag + "\n")
    assert not flag_matches(SECRET, key(), "intranet", flag.lower())
    assert not flag_matches(SECRET, key(participant="akoval"), "intranet", flag)


def test_whose_flag_finds_the_owner():
    friends = ["akoval", "jsmith", "mlee"]
    pasted = make_flag(SECRET, key(participant="mlee"), "intranet")
    assert whose_flag(SECRET, "lab4", "pcap_basic_auth", "intranet", pasted, friends) == "mlee"
    assert whose_flag(SECRET, "lab4", "pcap_basic_auth", "intranet", "FLAG{0000}", friends) is None


def test_custom_flag_format():
    assert make_flag(SECRET, key(), "x", "DW-%s").startswith("DW-")
    with pytest.raises(SeedError):
        make_flag(SECRET, key(), "x", "no hole here")


def test_rng_is_per_value():
    a = rng_for(SECRET, key(), "var:port").random()
    assert a == rng_for(SECRET, key(), "var:port").random()
    assert a != rng_for(SECRET, key(), "var:other").random()


@pytest.mark.parametrize("bad", [
    SeedKey(event="", participant="a", lab_key="b"),
    SeedKey(event="a|b", participant="a", lab_key="b"),
])
def test_bad_seed_parts_refused(bad):
    with pytest.raises(SeedError):
        make_flag(SECRET, bad, "x")


def test_short_secret_refused():
    with pytest.raises(SeedError):
        make_flag(b"short", key(), "x")
