#!/usr/bin/env python3
"""Create a ForgeRange login from the command line (the first admin on a new
server has no other way in). The password is typed at a prompt, never given
on the command line, so it does not land in shell history.

Run from the repo root, as the service user, so .env is read:
    sudo -u forgerange /opt/forgerange/venv/bin/python scripts/create_user.py tim
    sudo -u forgerange /opt/forgerange/venv/bin/python scripts/create_user.py \\
        --role instructor jsmith
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import logging  # noqa: E402

logging.disable(logging.CRITICAL)  # the engine echoes SQL; keep the prompt clean

from app.config import settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402
from app.models.enums import RoleType  # noqa: E402

MIN_LENGTH = 12


def ask_password() -> str:
    first = getpass.getpass("Password: ")
    if len(first) < MIN_LENGTH:
        raise SystemExit(f"Use at least {MIN_LENGTH} characters.")
    if getpass.getpass("Same password again: ") != first:
        raise SystemExit("The two passwords do not match.")
    return first


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("username")
    parser.add_argument(
        "--role",
        default=RoleType.super_admin.value,
        choices=[r.value for r in RoleType],
        help="default: super_admin",
    )
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == args.username).first():
            print(f"A user named {args.username!r} already exists.", file=sys.stderr)
            return 1
        password = ask_password()
        user = User(
            username=args.username,
            password_hash=hash_password(password),
            role=RoleType(args.role),
            platform_roles=[args.role],
            # Single-org server: every login belongs to its one organization.
            org_id=settings.ORG_ID if settings.ORG_MODE == "single" else None,
        )
        db.add(user)
        db.commit()
        print(f"Created {args.role} {args.username!r}.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
