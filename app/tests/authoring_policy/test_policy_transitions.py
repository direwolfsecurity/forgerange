#/app/tests/authoring_policy/test_policy_transitions.py
from app.authoring.policy import compute_authoring_policy
from .helpers import experience, validation


def test_draft_can_enter_measurable_when_validation_allows(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("draft"),
        validation=validation(),
        actor=actor_with_write
    )

    meas = policy["lifecycle"]["can_transition_to"]["measurable"]
    assert meas["allowed"] is True
    assert meas["reasons"] == []

def test_publishable_blocked_by_warnings(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("measurable"),
        validation=validation(warnings=["open constraints"]),
        actor=actor_with_write
    )

    pub = policy["lifecycle"]["can_transition_to"]["publishable"]
    assert pub["allowed"] is False
    assert pub["reasons"][0]["code"] == "WARNINGS_PRESENT"

def test_operational_requires_publishable(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("measurable"),
        validation=validation(can_operational=False),
        actor=actor_with_write
    )

    op = policy["lifecycle"]["can_transition_to"]["operational"]
    assert op["allowed"] is False
    assert op["reasons"][0]["code"] == "NOT_PUBLISHABLE"

def test_measurable_cannot_enter_operational(actor_with_write):
    policy = compute_authoring_policy(
        experience=experience("measurable"),
        validation=validation(can_operational=False),
        actor=actor_with_write
    )

    op = policy["lifecycle"]["can_transition_to"]["operational"]
    assert op["allowed"] is False
    assert op["reasons"][0]["code"] == "NOT_PUBLISHABLE"
