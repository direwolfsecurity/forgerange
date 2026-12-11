"""Test helpers for paths: a small learn repo zip with one path in it."""

import io
import json
import zipfile
from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, Team, TeamMember, User
from app.models.enums import RoleType

STEP_DOC = """# Tier 1: Online

## The story

> Get the office online.

## Build

**N1. Point at the ISP.**

## Instructor notes

- Common mistake: the route points at the firewall itself.

## Check

| # | Check |
|---|---|
| C1 | ping works |
"""


def path_meta(key="test-ladder", version="1.0.0", **extra):
    meta = {
        "schema": 1, "id": key, "title": "Test ladder", "summary": "For tests.", "version": version,
        "unit": "team", "intro": "README.md", "authors": ["A Teacher"], "publisher": "Dire Wolf Security",
        "license": "CC-BY-SA-4.0",
        "changes": [{"version": version, "date": "2026-12-11", "notes": "First."}],
        "steps": [
            {"id": "tier-1", "title": "Tier 1: Online", "phase": "Individual", "doc": "tier-01.md",
             "learn": ["test-ports"], "labs": ["find-the-service"]},
            {"id": "tier-2", "title": "Tier 2: Front door", "doc": "tier-02.md"},
        ],
        "guides": [
            {"id": "service-checks", "title": "Service checks", "doc": "checks.md", "audience": "everyone"},
            {"id": "red-side", "title": "The red side", "doc": "red.md", "audience": "teachers"},
        ],
    }
    meta.update(extra)
    return meta


def path_files(meta=None) -> dict[str, str]:
    return {
        "path.json": json.dumps(meta if meta is not None else path_meta()),
        "README.md": "# Test ladder\n\nIntro.\n\n## Instructor notes\n\nSecret.\n",
        "tier-01.md": STEP_DOC,
        "tier-02.md": "# Tier 2\n\nClose the doors.\n",
        "checks.md": "# Checks\n",
        "red.md": "# Red\n\nThe plays.\n",
    }


def learn_zip(paths: dict[str, dict[str, str]], prefix="learn-main/") -> bytes:
    """paths: folder -> {file name: text}, written under paths/<folder>/."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}README.md", "readme")
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, files in paths.items():
            for name, text in files.items():
                archive.writestr(f"{prefix}paths/{folder}/{name}", text)
    return buffer.getvalue()


def make_org(db):
    org = Organization(name=f"Org-{uuid4().hex[:8]}")
    db.add(org)
    db.flush()
    return org


def make_user(db, role=RoleType.player, org=None):
    user = User(
        username=f"u{uuid4().hex[:10]}",
        password_hash=hash_password("pw-not-used-12"),
        role=role,
        platform_roles=[role.value],
        org_id=org.id if org else None,
    )
    db.add(user)
    db.flush()
    return user


def make_team(db, org, *members, name=None):
    team = Team(name=name or f"Team-{uuid4().hex[:6]}", org_id=org.id)
    db.add(team)
    db.flush()
    for user in members:
        db.add(TeamMember(team_id=team.id, user_id=user.id))
    db.flush()
    return team
