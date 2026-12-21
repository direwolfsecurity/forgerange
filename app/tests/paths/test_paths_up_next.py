"""Which step a team is "up next" on when the teacher has not set one."""

from app.routes.paths import _up_next
from app.schemas.paths import PathStepOut


def _steps(passed: set[str]) -> list[PathStepOut]:
    ids = ["tier-0", "tier-1", "tier-2", "tier-3", "tier-4"]
    return [PathStepOut(id=i, title=i, passed=i in passed) for i in ids]


def test_nothing_passed_starts_at_the_first_step():
    assert _up_next(_steps(set())) == "tier-0"


def test_class_that_started_at_tier_2_is_not_sent_back_to_tier_0():
    # Tiers 0 and 1 were skipped (never signed off); Tier 2 is done.
    assert _up_next(_steps({"tier-2"})) == "tier-3"


def test_everything_after_the_last_sign_off_is_done_goes_back_to_a_gap():
    assert _up_next(_steps({"tier-1", "tier-2", "tier-3", "tier-4"})) == "tier-0"


def test_all_passed_means_none():
    assert _up_next(_steps({"tier-0", "tier-1", "tier-2", "tier-3", "tier-4"})) is None
