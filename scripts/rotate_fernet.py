#!/usr/bin/env python3
"""
Re-encrypt stored Proxmox passwords under the newest Fernet key.

An operator step, run by hand with the OWNER database role (the app never does
this on boot). See docs/fernet_rotation_runbook.md for the full procedure.

    python scripts/rotate_fernet.py                       # dry run (the default)
    python scripts/rotate_fernet.py --apply --backup-file ~/fernet-backup.json

Reads FORGERANGE_FERNET_KEY (newest first: "new,old") and
MIGRATION_DATABASE_URL from the environment or .env.

A dry run reports, per node, which key position decrypts its password and
changes nothing. --apply requires --backup-file: the old tokens are written
there (mode 0600, refusing to overwrite) and flushed BEFORE the change is
committed. If any node cannot be decrypted, nothing at all is written.
Output never includes a password or a token.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import create_engine  # noqa: E402

import app.config  # noqa: E402,F401  (loads .env)
from app.core.fernet_keys import ENV_VAR, KeyConfigError, fernets  # noqa: E402
from app.services.secret_rotation import RotationAborted, rotate_nodes  # noqa: E402


def _print_report(report) -> None:
    print(f"{'NODE':<28} {'ID':<38} {'KEY':<6} ACTION")
    for r in report.rows:
        pos = "-" if r.key_position is None else f"#{r.key_position + 1}"
        print(f"{(r.name or '(unnamed)'):<28} {str(r.node_id):<38} {pos:<6} {r.action}")
    print()
    print(report.summary())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    ap.add_argument("--backup-file", help="where to save the old tokens (required with --apply)")
    args = ap.parse_args(argv)

    keys = os.environ.get(ENV_VAR)
    try:
        ring = fernets(keys)
    except KeyConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    url = os.environ.get("MIGRATION_DATABASE_URL")
    if not url:
        print("error: MIGRATION_DATABASE_URL is not set (the owner role is required)", file=sys.stderr)
        return 2

    backup = None
    if args.apply:
        if not args.backup_file:
            print("error: --apply requires --backup-file", file=sys.stderr)
            return 2
        backup = Path(args.backup_file).expanduser()
        if backup.exists():
            print(f"error: {backup} already exists; refusing to overwrite a backup", file=sys.stderr)
            return 2
        if len(ring) < 2:
            print("note: only one key is listed, so there is nothing to rotate to.", file=sys.stderr)

    engine = create_engine(url)
    with engine.connect() as conn:
        try:
            report = rotate_nodes(conn, keys, apply=args.apply)
        except RotationAborted as e:
            conn.rollback()
            print(f"ABORTED: {e}", file=sys.stderr)
            return 1

        _print_report(report)

        if not args.apply:
            print("\nDry run: nothing was changed. Add --apply --backup-file PATH to rotate.")
            return 0 if report.ok else 1

        if not report.changed:
            conn.rollback()
            print("Nothing to rotate.")
            return 0

        # Make the backup durable BEFORE committing the change.
        names = {r.node_id: r.name for r in report.rows}
        try:
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(
                    {
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "note": "OLD password_encrypted tokens, readable only with the old key",
                        "nodes": {
                            str(i): {"name": names[i], "password_encrypted": tok}
                            for i, tok in report.changed.items()
                        },
                    },
                    fh,
                    indent=2,
                )
                fh.flush()
                os.fsync(fh.fileno())
        except Exception as e:
            conn.rollback()
            print(f"ABORTED: could not write the backup ({e}). Nothing was changed.", file=sys.stderr)
            return 1

        conn.commit()
        print(f"\nBackup of the old tokens: {backup} (mode 600). Keep it until you are sure.")

    # Verify from a fresh connection: every changed row must now decrypt with
    # the newest key ALONE.
    from sqlalchemy import text

    newest = ring[0]
    with engine.connect() as conn:
        for node_id in report.changed:
            tok = conn.execute(
                text("SELECT password_encrypted FROM forgerange.proxmox_nodes WHERE id = :n"),
                {"n": node_id},
            ).scalar_one()
            newest.decrypt(tok.encode())  # raises if not readable by the newest key
    print(f"Verified: {len(report.changed)} node(s) now decrypt with the newest key alone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
