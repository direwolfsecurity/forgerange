# app/services/operations/admin_log.py
#
# Write one line to the admin log (forgerange.admin_events). Callers pass
# plain words only: never a password, token secret or VNC password.

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.admin_event import AdminEvent

DETAIL_MAX = 500


def log_admin(db: Session, *, actor_id, kind: str, server: str | None = None,
              target: str | None = None, ok: bool = True, detail: str = "") -> AdminEvent:
    """Add the line to this database session; the caller commits."""
    event = AdminEvent(actor_id=actor_id, kind=kind, server=server, target=target, ok=ok,
                       detail=(detail or "")[:DETAIL_MAX])
    db.add(event)
    db.flush()
    return event
