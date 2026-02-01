import pytest
from .experiences import sensor_no_compatible_target_experience
from .expected_results import sensor_no_compatible_target_expected


@pytest.fixture
def golden_validation_cases(
    empty_experience,
    empty_experience_expected,
    framework_only_experience,
    framework_only_expected,
    dimension_no_anchor_experience,
    dimension_no_anchor_expected,
    anchor_no_sensor_experience,
    anchor_no_sensor_expected,
    sensor_no_constraints_experience,
    sensor_no_constraints_expected,
    constraints_no_targets_experience,
    constraints_no_targets_expected,
    targets_no_reset_policy_experience,
    targets_no_reset_policy_expected,
    sensor_no_compatible_target_experience,
    sensor_no_compatible_target_expected,
):
    return [
        ("CASE_01_EMPTY_DRAFT", empty_experience, empty_experience_expected),
        ("CASE_02_FRAMEWORK_ONLY", framework_only_experience, framework_only_expected),
        ("CASE_03_DIMENSION_NO_ANCHOR", dimension_no_anchor_experience, dimension_no_anchor_expected),
        ("CASE_04_ANCHOR_NO_SENSOR", anchor_no_sensor_experience, anchor_no_sensor_expected),
        ("CASE_05_SENSOR_NO_CONSTRAINTS", sensor_no_constraints_experience, sensor_no_constraints_expected),
        ("CASE_06_CONSTRAINTS_NO_TARGETS", constraints_no_targets_experience, constraints_no_targets_expected),
        ("CASE_07_TARGETS_NO_RESET_POLICY", targets_no_reset_policy_experience, targets_no_reset_policy_expected),
        ("CASE_08_SENSOR_NO_COMPATIBLE_TARGET", sensor_no_compatible_target_experience, sensor_no_compatible_target_expected),
    ]
