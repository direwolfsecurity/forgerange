"""A made-up learn repo zip, for the tests only."""

import io
import json
import zipfile
from uuid import uuid4

from app.core.security import hash_password
from app.models import Organization, User
from app.models.enums import RoleType

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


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


def pack_meta(key="test-ports", version="1.0.0", **extra):
    meta = {
        "schema": 1, "id": key, "type": "flashcards", "title": "Test ports", "summary": "For tests.",
        "version": version, "level": "intro", "minutes": 5, "frameworks": ["attack:T1046"],
    }
    meta.update(extra)
    return meta


def cards(n=3, image=False):
    out = [{"id": f"c{i}", "front": f"Q{i}?", "back": f"A{i}."} for i in range(1, n + 1)]
    if image:
        out[0]["image"] = "images/net.png"
        out[0]["image_alt"] = "A network"
    return {"cards": out}


def repo_zip(packs: dict[str, tuple[dict, dict]], prefix="learn-v0.1.0/", extra: dict | None = None) -> bytes:
    """packs: folder -> (pack.json, cards.json)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{prefix}README.md", "readme")
        archive.writestr(f"{prefix}catalog.json", json.dumps({"schema": 1, "packs": []}))
        for folder, (meta, items) in packs.items():
            archive.writestr(f"{prefix}packs/{folder}/pack.json", json.dumps(meta))
            archive.writestr(f"{prefix}packs/{folder}/cards.json", json.dumps(items))
        for name, data in (extra or {}).items():
            archive.writestr(prefix + name, data)
    return buffer.getvalue()
