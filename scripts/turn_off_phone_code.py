#!/usr/bin/env python3
"""Turn off the phone code (2FA) of one login: for a lost phone when the
recovery codes are gone too. The password stays the same.

Run from the repo root, as the service user, so .env is read:
    sudo -u forgerange /opt/forgerange/venv/bin/python scripts/turn_off_phone_code.py tim
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import logging  # noqa: E402

logging.disable(logging.CRITICAL)  # the engine echoes SQL; keep the prompt clean

from app.db import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.services import phone_codes  # noqa: E402
from app.services.operations.admin_log import log_admin  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        print(__doc__)
        return 2
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == sys.argv[1]).first()
        if user is None:
            print(f"There is no user named {sys.argv[1]!r}.", file=sys.stderr)
            return 1
        if not phone_codes.turn_off(db, user):
            print(f"{user.username} has no phone code.")
            return 0
        log_admin(db, actor_id=None, kind="login.phone_code", target=user.username,
                  detail="Turned off on the server (scripts/turn_off_phone_code.py)")
        db.commit()
        print(f"The phone code of {user.username} is off. They can turn it on again under My account.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
