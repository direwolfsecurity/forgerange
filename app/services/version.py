# app/services/version.py
#
# Which ForgeRange code this server runs: the version in the repo's VERSION
# file and the git commit of the checkout (/opt/forgerange). Shown in the
# footer of every page, so a teacher can tell whether an update is live.
#
# The commit is read straight from the .git folder (no git program needed,
# and no "dubious ownership" refusal when the service user is not the owner).
# FORGERANGE_COMMIT in the environment wins, for installs without .git.

from __future__ import annotations

import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]


def _read(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _git_dir(root: Path) -> Optional[Path]:
    """The .git folder, or where a .git file (worktree) points."""
    dot = root / ".git"
    if dot.is_dir():
        return dot
    text = _read(dot)
    if text and text.startswith("gitdir:"):
        target = Path(text.split(":", 1)[1].strip())
        return target if target.is_absolute() else (root / target)
    return None


def _commit(root: Path) -> Optional[str]:
    """The full commit id of HEAD, from .git/HEAD, a loose ref or packed-refs."""
    git = _git_dir(root)
    if git is None:
        return None
    head = _read(git / "HEAD")
    if not head:
        return None
    if not head.startswith("ref:"):
        return head  # a detached HEAD holds the commit itself
    ref = head.split(":", 1)[1].strip()
    # A worktree keeps its refs in the main repository's folder.
    common = git
    common_text = _read(git / "commondir")
    if common_text:
        common = (git / common_text).resolve()
    for place in (git, common):
        value = _read(place / ref)
        if value:
            return value
        packed = _read(place / "packed-refs") or ""
        for line in packed.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref:
                return parts[0]
    return None


def _branch(root: Path) -> Optional[str]:
    git = _git_dir(root)
    head = _read(git / "HEAD") if git else None
    if head and head.startswith("ref: refs/heads/"):
        return head[len("ref: refs/heads/"):]
    return None


@lru_cache(maxsize=1)
def version_info() -> dict:
    """{version, commit, short, branch, started_at, org_mode}. Read once per start: new
    code is only live after a restart anyway."""
    commit = os.getenv("FORGERANGE_COMMIT") or _commit(ROOT)
    return {
        "version": _read(ROOT / "VERSION") or "unknown",
        "commit": commit,
        "short": commit[:7] if commit else None,
        "branch": _branch(ROOT),
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        # single or multi: the menu shows Organizations only in multi-org installs.
        "org_mode": _org_mode(),
    }


def _org_mode() -> str:
    from app.config import settings

    return "single" if getattr(settings, "ORG_MODE", "multi") == "single" else "multi"
