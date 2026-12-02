#!/usr/bin/env python3
"""Make sure an organization with this name exists, and print its id.

Used by deploy/classroom/install.sh --single-org: on a single-org server the
one organization's id goes into .env as FORGERANGE_ORG_ID.

    sudo -u forgerange /opt/forgerange/venv/bin/python scripts/ensure_org.py "My School"
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import logging  # noqa: E402

logging.disable(logging.CRITICAL)  # the engine echoes SQL; keep stdout to the id

from app.db import SessionLocal  # noqa: E402
from app.models import Organization  # noqa: E402


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print('usage: ensure_org.py "Organization name"', file=sys.stderr)
        return 2
    name = sys.argv[1].strip()
    db = SessionLocal()
    try:
        org = db.query(Organization).filter(Organization.name == name).first()
        if org is None:
            org = Organization(name=name)
            db.add(org)
            db.commit()
            db.refresh(org)
        print(org.id)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
