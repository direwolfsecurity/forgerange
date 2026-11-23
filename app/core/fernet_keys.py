# app/core/fernet_keys.py
#
# FORGERANGE_FERNET_KEY holds one key, or several separated by commas, newest
# first. The first key encrypts; every listed key can decrypt. That is what
# makes rotation possible without downtime: list "new,old", re-encrypt the
# stored secrets (scripts/rotate_fernet.py), then drop "old".
#
# Pure: no environment, no database. A key value is never echoed in an error.

from cryptography.fernet import Fernet, MultiFernet

ENV_VAR = "FORGERANGE_FERNET_KEY"


class KeyConfigError(RuntimeError):
    """The key setting is missing or malformed. Raised at boot so the app
    refuses to start rather than run with a key it cannot use."""


def parse_keys(value: str | None) -> list[str]:
    keys = [k.strip() for k in (value or "").split(",") if k.strip()]
    if not keys:
        raise KeyConfigError(f"{ENV_VAR} is not set in .env or environment variables")
    if len(set(keys)) != len(keys):
        raise KeyConfigError(f"{ENV_VAR} lists the same key more than once")
    return keys


def fernets(value: str | None) -> list[Fernet]:
    """One validated Fernet per listed key, in order (index 0 is the newest)."""
    out = []
    for i, key in enumerate(parse_keys(value), start=1):
        try:
            out.append(Fernet(key.encode()))
        except Exception:
            raise KeyConfigError(
                f"{ENV_VAR} key #{i} is not a valid Fernet key "
                "(32 url-safe base64-encoded bytes)"
            ) from None
    return out


def build_multifernet(value: str | None) -> MultiFernet:
    return MultiFernet(fernets(value))
