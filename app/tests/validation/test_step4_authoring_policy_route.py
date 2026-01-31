# tests/validation/test_step4_authoring_policy_route.py

from fastapi.routing import APIRoute
from app.main import app


def test_authoring_policy_route_exists():
    """
    Step 4 contract:
    The authoring policy read endpoint must exist and be mounted.
    """

    expected = (
        "GET",
        "/api/read/experiences/{experience_id}/authoring-policy",
    )

    found = set()

    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods:
                found.add((method, route.path))

    assert expected in found, (
        "Authoring policy route is missing.\n"
        "Expected GET /api/read/experiences/{experience_id}/authoring-policy\n"
        "If this fails, frontend authoring UI cannot function."
    )
