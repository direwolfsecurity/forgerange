
#/app/tests/authoring_policy/test_policy_capabilities.py
from app.authoring.policy import compute_authoring_policy
from .helpers import experience, validation


def test_read_only_actor_cannot_edit(actor_read_only):

    policy = compute_authoring_policy(
        experience=experience("draft"),
        validation=validation(),
        actor=actor_read_only
    )

    for facet in policy["facets"].values():
        editor = facet["editor"]
        assert editor["mode"] == "read"
        assert editor["enabled"] is False
        assert editor["reasons"][0]["code"] == "INSUFFICIENT_CAPABILITY"

def test_read_only_actor_cannot_transition(actor_read_only):
    policy = compute_authoring_policy(
        experience=experience("draft"),
        validation=validation(),
        actor=actor_read_only
    )

    for transition in policy["lifecycle"]["can_transition_to"].values():
        assert transition["allowed"] is False
        assert transition["reasons"][0]["code"] == "INSUFFICIENT_CAPABILITY"

def test_disabled_controls_always_have_reasons(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("measurable"),
        validation=validation(warnings=["x"]),
        actor=actor_with_write
    )

    for t in policy["lifecycle"]["can_transition_to"].values():
        if not t["allowed"]:
            assert len(t["reasons"]) > 0
            for r in t["reasons"]:
                assert "code" in r
                assert "message" in r


