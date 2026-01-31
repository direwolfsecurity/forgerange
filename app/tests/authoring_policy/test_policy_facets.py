#/app/tests/authoring_policy/test_policy_facets.py
from app.authoring.policy import compute_authoring_policy
from .helpers import experience, validation


def test_facets_editable_in_draft(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("draft"),
        validation=validation(),
        actor=actor_with_write
    )

    for facet in policy["facets"].values():
        assert facet["editor"]["mode"] == "edit"
        assert facet["editor"]["enabled"] is True

def test_facets_locked_in_operational(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("operational"),
        validation=validation(),
        actor=actor_with_write
    )

    for facet in policy["facets"].values():
        editor = facet["editor"]
        assert editor["mode"] == "locked"
        assert editor["enabled"] is False
        assert editor["reasons"][0]["code"] == "OPERATIONAL_LOCK"