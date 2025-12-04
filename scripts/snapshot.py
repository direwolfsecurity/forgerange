#!/usr/bin/env python3
"""
ForgeRange Agentic Harness v1 – Snapshot Tool

Usage:
    python scripts/snapshot.py

Creates a JSON snapshot of the repo (excluding heavy/derived dirs) so we can
compare before/after runs of agentic refactors.
"""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

# Directories to ignore entirely
IGNORED_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "node_modules",
    ".next",
    "dist",
    "build",
    "venv",
    ".venv",
    "env",
    ".env",
}

# File extensions worth snapshotting (you can add more as needed)
INTERESTING_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".toml",
    ".yml",
    ".yaml",
    ".sql",
    ".env",
}


def is_interesting_file(path: Path) -> bool:
    if not path.is_file():
        return False
    ext = path.suffix.lower()
    return ext in INTERESTING_EXTENSIONS


def short_hash_for_file(path: Path, chunk_size: int = 65536) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    # Shorten for readability
    return h.hexdigest()[:12]


def build_snapshot(root: Path) -> dict:
    entries = []

    for dirpath, dirnames, filenames in os.walk(root):
        # Strip ignored dirs in-place so walk() skips them
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]

        for filename in filenames:
            full_path = Path(dirpath) / filename
            rel_path = full_path.relative_to(root)

            if not is_interesting_file(full_path):
                continue

            try:
                file_hash = short_hash_for_file(full_path)
            except Exception as e:
                print(f"WARNING: Could not hash {rel_path}: {e}")
                continue

            entries.append(
                {
                    "path": str(rel_path),
                    "hash": file_hash,
                }
            )

    # Sort for determinism
    entries.sort(key=lambda x: x["path"])
    snapshot = {
        "root": str(root),
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "entries": entries,
    }
    return snapshot


def save_snapshot(snapshot: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    out_path = out_dir / f"snapshot-{timestamp}.json"

    with out_path.open("w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2, sort_keys=True)

    return out_path


def main():
    repo_root = Path(__file__).resolve().parent.parent
    snapshots_dir = repo_root / "snapshots"

    print(f"🔍 Building snapshot from: {repo_root}")
    snapshot = build_snapshot(repo_root)
    out_path = save_snapshot(snapshot, snapshots_dir)

    print(f"✅ Snapshot saved to: {out_path}")
    print(f"📦 Files tracked: {len(snapshot['entries'])}")
    print("   (Use diff tools or jq to compare snapshots between runs.)")


if __name__ == "__main__":
    main()
