# app/services/phone_codes.py
#
# Optional phone codes (2FA) for teacher and admin logins: the usual 6 digits
# that change every 30 seconds (TOTP, RFC 6238). The phone and ForgeRange each
# work the code out from a shared secret and the clock, so no internet is needed.

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.core.security import fernet_decrypt, fernet_encrypt
from app.models.enums import RoleType
from app.models.user_phone_code import UserPhoneCode

STEP_SECONDS = 30
DIGITS = 6
CLOCK_SLACK = 1                  # steps early or late: phones and servers drift
RECOVERY_CODES = 8
STAFF_ROLES = (RoleType.instructor, RoleType.admin, RoleType.super_admin)
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"      # no look-alikes: typed from paper


def allowed(user) -> bool:
    return getattr(user, "role", None) in STAFF_ROLES


def code_at(secret: str, step: int) -> str:
    """The 6 digits for one 30-second step (RFC 4226)."""
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    start = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[start:start + 4])[0] & 0x7FFFFFFF
    return str(number % 10 ** DIGITS).zfill(DIGITS)


def _step_now() -> int:
    return int(time.time()) // STEP_SECONDS


def _hash(recovery_code: str) -> str:
    return hashlib.sha256(recovery_code.encode()).hexdigest()


def is_on(db: Session, user) -> bool:
    return (db.query(UserPhoneCode.user_id)
            .filter(UserPhoneCode.user_id == user.id, UserPhoneCode.on_since.isnot(None)).first()) is not None


def recovery_left(db: Session, user) -> int:
    row = db.get(UserPhoneCode, user.id)
    return len(row.recovery_hashes) if row and row.on_since else 0


def begin(db: Session, user) -> str:
    """A new secret for the phone. Not asked for until confirm() has seen a code."""
    row = db.get(UserPhoneCode, user.id)
    if row is None:
        row = UserPhoneCode(user_id=user.id)
        db.add(row)
    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    row.secret_encrypted, row.on_since, row.last_step, row.recovery_hashes = fernet_encrypt(secret), None, 0, []
    db.flush()
    return secret


def confirm(db: Session, user, code: str) -> Optional[list[str]]:
    """Turn it on when the phone shows the right code. The recovery codes are
    only returned here: ForgeRange keeps their hashes."""
    row = _locked(db, user)
    if row is None or row.on_since is not None or not _use_digits(row, _plain(code)):
        return None
    codes = ["".join(secrets.choice(LETTERS) for _ in range(12)) for _ in range(RECOVERY_CODES)]
    row.on_since, row.recovery_hashes = datetime.now(timezone.utc), [_hash(c) for c in codes]
    db.flush()
    return ["-".join(c[i:i + 4] for i in range(0, 12, 4)) for c in codes]


def use(db: Session, user, code: str) -> bool:
    """Is this code right? It is used up either way it was meant: a phone code
    works once, and so does a recovery code. The caller commits."""
    row = _locked(db, user)
    if row is None or row.on_since is None:
        return False
    plain = _plain(code)
    if len(plain) == DIGITS:
        ok = _use_digits(row, plain)
    else:
        ok = _hash(plain) in row.recovery_hashes
        row.recovery_hashes = [h for h in row.recovery_hashes if h != _hash(plain)]
    db.flush()
    return ok


def turn_off(db: Session, user) -> bool:
    return db.query(UserPhoneCode).filter(UserPhoneCode.user_id == user.id).delete() > 0


def _locked(db: Session, user) -> Optional[UserPhoneCode]:
    """Locked until the commit, so one code can't be used by two requests at once."""
    return (db.query(UserPhoneCode).filter(UserPhoneCode.user_id == user.id)
            .populate_existing().with_for_update().first())


def _plain(code: str) -> str:
    return re.sub(r"[\s-]", "", code).lower()


def _use_digits(row: UserPhoneCode, code: str) -> bool:
    secret, now = fernet_decrypt(row.secret_encrypted), _step_now()
    for step in range(now - CLOCK_SLACK, now + CLOCK_SLACK + 1):
        if step > row.last_step and hmac.compare_digest(code_at(secret, step).encode(), code.encode()):
            row.last_step = step
            return True
    return False


# ------------------------------------------------------------------ what the phone scans

def app_link(username: str, secret: str) -> str:
    return (f"otpauth://totp/ForgeRange:{quote(username, safe='')}?secret={secret}&issuer=ForgeRange"
            f"&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}")


def qr_picture(link: str) -> str:
    """The link as a QR code (an SVG in a data: address). Made here: no internet."""
    import segno
    return segno.make(link, error="m").svg_data_uri(scale=5, border=4, dark="#000", light="#fff")
