#!/usr/bin/env python3

import sys
from pathlib import Path
from fastapi.routing import APIRoute

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.main import app

SNAPSHOT_FILE = REPO_ROOT / "scripts" / "endpoint_snapshot.txt"


def load_snapshot():
    if not SNAPSHOT_FILE.exists():
        print("❌ endpoint_snapshot.txt not found.")
        print("Create it once from the current route list.")
        sys.exit(1)

    return {
        line.strip()
        for line in SNAPSHOT_FILE.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }


def current_routes():
    routes = set()

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue

        for method in route.methods:
            routes.add(f"{method} {route.path}")

    return routes


def run():
    snapshot = load_snapshot()
    current = current_routes()

    added = current - snapshot
    removed = snapshot - current

    if added or removed:
        print("❌ Endpoint freeze violation detected:\n")

        if added:
            print("➕ New endpoints (not in snapshot):")
            for r in sorted(added):
                print(f"  + {r}")

        if removed:
            print("\n➖ Missing endpoints (were in snapshot):")
            for r in sorted(removed):
                print(f"  - {r}")

        sys.exit(1)

    print("✅ Endpoint freeze check passed (no drift)")
    sys.exit(0)


if __name__ == "__main__":
    run()
