# FORGERANGE_FERNET_KEY is a comma-separated list, newest first. The first key
# encrypts; every key can decrypt, so a rotation needs no downtime. Pure: no DB,
# no environment.

import pytest
from cryptography.fernet import Fernet, InvalidToken

from app.core.fernet_keys import KeyConfigError, build_multifernet, parse_keys

NEW, OLD = Fernet.generate_key().decode(), Fernet.generate_key().decode()


def test_a_single_key_works_as_before():
    assert parse_keys(NEW) == [NEW]
    mf = build_multifernet(NEW)
    assert mf.decrypt(mf.encrypt(b"pw")) == b"pw"


def test_keys_are_ordered_newest_first_and_tolerate_whitespace_and_a_trailing_comma():
    assert parse_keys(f" {NEW} , {OLD},") == [NEW, OLD]


@pytest.mark.parametrize("bad", [None, "", "   ", ",", " , "])
def test_no_keys_is_an_error(bad):
    with pytest.raises(KeyConfigError, match="not set"):
        parse_keys(bad)


def test_an_invalid_key_is_named_by_position_and_never_echoed():
    junk = "not-a-real-key-value"
    with pytest.raises(KeyConfigError) as e:
        build_multifernet(f"{NEW},{junk}")
    assert "#2" in str(e.value)
    assert junk not in str(e.value) and NEW not in str(e.value)


def test_the_same_key_twice_is_an_error():
    with pytest.raises(KeyConfigError, match="more than once"):
        parse_keys(f"{NEW},{NEW}")


def test_encrypt_uses_the_first_key_only():
    token = build_multifernet(f"{NEW},{OLD}").encrypt(b"pw")
    assert Fernet(NEW.encode()).decrypt(token) == b"pw"
    with pytest.raises(InvalidToken):
        Fernet(OLD.encode()).decrypt(token)


def test_a_token_written_under_the_old_key_still_decrypts_while_both_are_listed():
    token = Fernet(OLD.encode()).encrypt(b"pw")
    assert build_multifernet(f"{NEW},{OLD}").decrypt(token) == b"pw"
    with pytest.raises(InvalidToken):
        build_multifernet(NEW).decrypt(token)  # new alone cannot read it yet


def test_rotate_moves_a_token_to_the_new_key():
    old_token = Fernet(OLD.encode()).encrypt(b"pw")
    rotated = build_multifernet(f"{NEW},{OLD}").rotate(old_token)
    assert build_multifernet(NEW).decrypt(rotated) == b"pw"  # new alone works
    with pytest.raises(InvalidToken):
        build_multifernet(OLD).decrypt(rotated)  # old alone no longer does
