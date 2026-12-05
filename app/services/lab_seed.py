# app/services/lab_seed.py
#
# Per-student seeds, generated values and flags for the lab renderer
# (docs/design/lab_renderer.md).
#
# Everything here is a keyed hash of (event, participant, lab, name) under one
# server secret. So:
#   - the same student always gets the same values, flags and files, and
#     ForgeRange never has to store them: it can make them again;
#   - another student gets different ones, so sharing answers does not work;
#   - without the secret, nobody can work out anyone's flag.
#
# The lab's version is deliberately NOT part of the key. Fixing a typo in a
# lab during an event must not change every student's flag halfway through.
#
# Pure: no database, no clock, no randomness except what the seed gives.

from __future__ import annotations

import hashlib
import hmac
import random
import re
from dataclasses import dataclass

# What a flag looks like by default: FLAG{16 hex characters}.
DEFAULT_FLAG_FORMAT = "FLAG{%s}"
FLAG_HEX_LENGTH = 16

# A flag format must hold exactly one %s, where the hex goes.
_FORMAT_OK = re.compile(r"^[^%]*%s[^%]*$")

# The key used when there is no student: the generic copy of a lab that a
# teacher can print or put in git. Its flags are not secret, on purpose.
EXAMPLE_SECRET = b"forgerange-example-not-secret"


class SeedError(ValueError):
    """A seed was asked for with missing or bad parts."""


@dataclass(frozen=True)
class SeedKey:
    """Who a lab is being made for. All three parts are plain strings."""

    event: str
    participant: str
    lab_key: str

    def check(self) -> None:
        for name in ("event", "participant", "lab_key"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise SeedError(f"seed part '{name}' must be a non-empty string")
            if "|" in value:
                raise SeedError(f"seed part '{name}' must not contain '|'")


def _mac(secret: bytes, *parts: str) -> bytes:
    if not isinstance(secret, bytes) or len(secret) < 16:
        raise SeedError("the lab secret must be at least 16 bytes")
    message = "|".join(parts).encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).digest()


def rng_for(secret: bytes, key: SeedKey, name: str) -> random.Random:
    """A random generator for ONE named value of one student's lab.

    Each value gets its own generator, so adding a new variable to a lab
    never changes the values that were already there.
    """
    key.check()
    digest = _mac(secret, "value", key.event, key.participant, key.lab_key, name)
    return random.Random(int.from_bytes(digest, "big"))


def make_flag(secret: bytes, key: SeedKey, flag_name: str, flag_format: str = DEFAULT_FLAG_FORMAT) -> str:
    """The flag one student must find for one named flag in a lab."""
    key.check()
    if not _FORMAT_OK.match(flag_format):
        raise SeedError("a flag format must contain exactly one %s")
    digest = _mac(secret, "flag", key.event, key.participant, key.lab_key, flag_name)
    return flag_format % digest.hex()[:FLAG_HEX_LENGTH]


def flag_matches(secret: bytes, key: SeedKey, flag_name: str, submitted: str,
                 flag_format: str = DEFAULT_FLAG_FORMAT) -> bool:
    """True if `submitted` is this student's flag. Spaces around it are ignored."""
    expected = make_flag(secret, key, flag_name, flag_format)
    return hmac.compare_digest(expected.encode("utf-8"), submitted.strip().encode("utf-8"))


def whose_flag(secret: bytes, event: str, lab_key: str, flag_name: str, submitted: str,
               participants: list[str], flag_format: str = DEFAULT_FLAG_FORMAT) -> str | None:
    """Which participant this flag belongs to, or None.

    Used when a submitted flag is wrong for the student who sent it: if it is
    another student's flag, that is recorded as evidence (it never scores).
    """
    for participant in participants:
        key = SeedKey(event=event, participant=participant, lab_key=lab_key)
        if flag_matches(secret, key, flag_name, submitted, flag_format):
            return participant
    return None
