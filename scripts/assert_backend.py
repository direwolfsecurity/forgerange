#!/usr/bin/env python3
"""
ForgeRange Agentic Harness v1 – Backend Assertion Tool

Checks:
  1. FastAPI app imports correctly and can generate OpenAPI.
  2. All endpoints listed in docs/ForgeRange_v2_API_spec.md are present in the app routes.

Usage:
    python scripts/assert_backend.py
"""

from __future__ import annotations

import importlib
import re
import sys
import traceback
from pathlib import Path
from typing import Set, Tuple

from fastapi import FastAPI
from fastapi.routing import APIRoute

# ---------------------------------------------------------------------------
# Add repo root to sys.path so `app` package can be imported
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# ---------------------------------------------------------------------------
# CONFIG – tweak if your layout differs
# ---------------------------------------------------------------------------

# Import path to your FastAPI app
BACKEND_APP_IMPORT = "app.main:app"

# Path to the canonical API spec file
API_SPEC_PATH = REPO_ROOT / "docs" / "ForgeRange_v2_API_spec.md"

# HTTP methods we care about
HTTP_METHODS = {"GET", "POST", "PUT", "DELETE"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_fastapi_app() -> FastAPI:
    try:
        module_path, app_name = BACKEND_APP_IMPORT.split(":", 1)
    except ValueError:
        raise SystemExit(
            f"❌ BACKEND_APP_IMPORT must be in form 'module:attr', got: {BACKEND_APP_IMPORT!r}"
        )

    try:
        module = importlib.import_module(module_path)
    except Exception:
        print(f"❌ Failed to import module: {module_path}")
        traceback.print_exc()
        raise SystemExit(1)

    try:
        app = getattr(module, app_name)
    except AttributeError:
        print(f"❌ Module {module_path!r} has no attribute {app_name!r}")
        raise SystemExit(1)

    if not isinstance(app, FastAPI):
        print(f"❌ {BACKEND_APP_IMPORT} is not a FastAPI instance.")
        raise SystemExit(1)

    return app


def parse_spec_routes(path: Path) -> Set[Tuple[str, str]]:
    """
    Parse route lines in the canonical spec, which list a method followed by a
    backticked path, e.g.

       ### GET `/api/me`
       * PUT `/api/users/{user_id}/password`

    and return a set of (method, path).
    """
    if not path.exists():
        raise SystemExit(f"❌ API spec file not found: {path}")

    pattern = re.compile(r"\b(GET|POST|PUT|DELETE)\b\s+`(/api[^`]*)`")
    routes: Set[Tuple[str, str]] = set()

    with path.open("r", encoding="utf-8") as f:
        for line in f:
            match = pattern.search(line)
            if not match:
                continue
            method, route_path = match.groups()
            routes.add((method.upper(), route_path.strip()))

    if not routes:
        print(
            f"⚠️  No routes were found in API spec file {path}. "
            "Check the formatting or the regex in parse_spec_routes()."
        )

    return routes


def collect_app_routes(app: FastAPI) -> Set[Tuple[str, str]]:
    actual: Set[Tuple[str, str]] = set()

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        route_path = route.path
        for method in route.methods:
            if method.upper() in HTTP_METHODS:
                actual.add((method.upper(), route_path))

    return actual


def find_duplicate_routes(app: FastAPI) -> list[Tuple[str, str]]:
    """
    Detect (method, path) pairs mounted more than once — e.g. a router
    included twice, or two routers defining the same path under the same
    prefix. Set-based collect_app_routes() silently dedupes this, so it
    needs its own pass over the raw route list.
    """
    seen: Set[Tuple[str, str]] = set()
    duplicates: list[Tuple[str, str]] = []

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            if method.upper() not in HTTP_METHODS:
                continue
            key = (method.upper(), route.path)
            if key in seen:
                duplicates.append(key)
            seen.add(key)

    return duplicates


def main() -> None:
    print("🔧 ForgeRange Agentic Harness v1 – Backend Assertions")

    # 1. Load FastAPI app
    print(f"• Importing FastAPI app from {BACKEND_APP_IMPORT!r}...")
    app = load_fastapi_app()
    print("  ✅ App imported successfully.")

    # 2. Validate that OpenAPI generation works
    print("• Generating OpenAPI schema...")
    try:
        _ = app.openapi()
        print("  ✅ OpenAPI schema generated successfully.")
    except Exception:
        print("  ❌ Failed to generate OpenAPI schema:")
        traceback.print_exc()
        raise SystemExit(1)

    # 3. Compare spec vs app routes
    print(f"• Parsing API spec from {API_SPEC_PATH}...")
    expected_routes = parse_spec_routes(API_SPEC_PATH)
    print(f"  📄 Routes from spec: {len(expected_routes)}")

    print("• Collecting routes from FastAPI app...")
    actual_routes = collect_app_routes(app)
    print(f"  📡 Routes mounted in app: {len(actual_routes)}")

    missing = expected_routes - actual_routes
    extra = actual_routes - expected_routes

    ok = True

    print("• Checking for duplicate (method, path) route registrations...")
    duplicates = find_duplicate_routes(app)
    if duplicates:
        ok = False
        print("\n❌ Duplicate routes (mounted more than once):")
        for method, path in sorted(set(duplicates)):
            print(f"   - {method:6} {path}")
    else:
        print("  ✅ No duplicate routes.")

    if missing:
        ok = False
        print("\n❌ Missing routes (in spec but NOT in app):")
        for method, path in sorted(missing):
            print(f"   - {method:6} {path}")

    if extra:
        print("\n⚠️ Extra routes (in app but NOT in spec):")
        for method, path in sorted(extra):
            print(f"   - {method:6} {path}")

    if ok:
        print("\n✅ Backend assertion checks passed. Spec and app are aligned.")
        sys.exit(0)
    else:
        print(
            "\n❌ Backend assertion checks failed. "
            "Fix the missing routes or update the API spec to match reality."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
