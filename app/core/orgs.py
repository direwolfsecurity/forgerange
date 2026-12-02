# app/core/orgs.py — single-org vs multi-org servers (FORGERANGE_ORG_MODE).

from __future__ import annotations

from uuid import UUID

from app.config import settings


def single_org_id() -> UUID | None:
    """On a single-org server (a classroom), the one organization's id.
    None on a multi-org server, or if FORGERANGE_ORG_ID is missing."""
    if settings.ORG_MODE != "single" or not settings.ORG_ID:
        return None
    try:
        return UUID(settings.ORG_ID)
    except ValueError:
        return None
