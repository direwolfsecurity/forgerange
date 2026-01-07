"""
ForgeRange V2 — Golden Validation Tests

This file asserts canonical validation truth.
If these tests fail, the validation engine is wrong.
"""

from importlib import import_module


def test_golden_validation_cases(golden_validation_cases):
    """
    Golden validation test.

    Iterates through all canonical golden cases and asserts:
    - lifecycle gates
    - blocking messages
    - warning messages

    This test is intentionally explicit and non-magic.
    """

    validate_experience = import_module(
        "validation.engine"
    ).validate_experience

    for case_id, authoring_state, expected in golden_validation_cases:
        print(case_id)
        result = validate_experience(authoring_state)

        # ------------------------------------------------------------
        # Lifecycle gates
        # ------------------------------------------------------------
        assert result["can_enter"] == expected["can_enter"], case_id

        # ------------------------------------------------------------
        # Blocking messages
        # ------------------------------------------------------------
        assert len(result["blocking"]) == len(expected["blocking"]), case_id

        for exp, act in zip(expected["blocking"], result["blocking"]):
            assert act["level"] == exp["level"], case_id
            assert act["facet"] == exp["facet"], case_id
            assert act["title"] == exp["title"], case_id

        # ------------------------------------------------------------
        # Warning messages
        # ------------------------------------------------------------
        assert len(result["warnings"]) == len(expected["warnings"]), case_id

        for exp, act in zip(expected["warnings"], result["warnings"]):
            assert act["level"] == exp["level"], case_id
            assert act["facet"] == exp["facet"], case_id
            assert act["title"] == exp["title"], case_id
