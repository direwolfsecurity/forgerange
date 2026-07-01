# scripts/assert_step12_read.py

import sys
from pathlib import Path
from fastapi.routing import APIRoute

# ---------------------------------------------------------------------------
# Add repo root to sys.path so `app` package can be imported
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.main import app

EXPECTED_ROUTES = {
    ("GET", "/api/read/experiences/{experience_id}/participants/{participant_id}/anchors"),
    ("GET", "/api/read/anchor-awards/{anchor_award_id}/trace"),
    ("GET", "/api/read/experiences/{experience_id}/participants/{participant_id}/state"),
    ("GET", "/api/read/experiences/{experience_id}/validation"),
    # Authoring read-side (GET-only, response_model-backed). Drives the frontend
    # authoring policy map and the dimensions facet view.
    ("GET", "/api/read/experiences/{experience_id}/authoring-policy"),
    ("GET", "/api/read/experiences/{experience_id}/dimensions"),
}


# Step-12 owns only these namespaces
STEP12_PREFIXES = (
    "/api/read/experiences/",
    "/api/read/anchor-awards/",
)

def run():
    found = set()

    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue

        if not route.path.startswith(STEP12_PREFIXES):
            continue

        # A6.2 — GET-only enforcement
        for method in route.methods:
            assert method == "GET", f"Non-GET method on {route.path}"
            found.add((method, route.path))

        # A6.3 — response_model must be defined
        assert route.response_model is not None, \
            f"Missing response_model on {route.path}"

    # Exact route match (no extras, no missing)
    assert found == EXPECTED_ROUTES, (
        "Step 12 route mismatch:\n"
        f"Expected: {EXPECTED_ROUTES}\n"
        f"Found: {found}"
    )

    print("✅ Step 12 read routes locked and verified")

if __name__ == "__main__":
    run()
