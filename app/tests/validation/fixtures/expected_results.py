import pytest

@pytest.fixture
def empty_experience_expected():
    return {
        "can_enter": {
            "measurable": False,
            "publishable": False,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "frameworks",
                "title": "No interpretive framework bound",
            },
            {
                "level": "BLOCK",
                "facet": "dimensions",
                "title": "No measurable dimensions declared",
            },
        ],
        "warnings": [
            {
                "level": "WARN",
                "facet": "constraints",
                "title": "No constraints declared",
            }
        ],
    }

@pytest.fixture
def framework_only_expected():
    """
    Expected validation result for CASE_02.
    """

    return {
        "can_enter": {
            "measurable": False,
            "publishable": False,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "dimensions",
                "title": "No measurable dimensions declared",
            }
        ],
        "warnings": [
            {
                "level": "WARN",
                "facet": "constraints",
                "title": "No constraints declared",
            }
        ],
    }

@pytest.fixture
def dimension_no_anchor_expected():
    """
    Expected validation result for CASE_03.
    """

    return {
        "can_enter": {
            "measurable": False,
            "publishable": False,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "anchors",
                "title": "No anchors bound to declared dimensions",
            }
        ],
        "warnings": [
            {
                "level": "WARN",
                "facet": "constraints",
                "title": "No constraints declared",
            }
        ],
    }

@pytest.fixture
def anchor_no_sensor_expected():
    """
    Expected validation result for CASE_04.
    """

    return {
        "can_enter": {
            "measurable": False,
            "publishable": False,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "sensors",
                "title": "No sensors bound to declared anchors",
            }
        ],
        "warnings": [
            {
                "level": "WARN",
                "facet": "constraints",
                "title": "No constraints declared",
            }
        ],
    }

@pytest.fixture
def sensor_no_constraints_expected():
    """
    Expected validation result for CASE_05.
    """

    return {
        "can_enter": {
            "measurable": True,
            "publishable": False,
            "operational": False,
        },
        "blocking": [],
        "warnings": [
            {
                "level": "WARN",
                "facet": "constraints",
                "title": "No constraints declared",
            }
        ],
    }

@pytest.fixture
def constraints_no_targets_expected():
    """
    Expected validation result for CASE_06.
    """

    return {
        "can_enter": {
            "measurable": True,
            "publishable": False,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "targets",
                "title": "No targets declared for experience",
            }
        ],
        "warnings": [],
    }

@pytest.fixture
def targets_no_reset_policy_expected():
    """
    Expected validation result for CASE_07.
    """

    return {
        "can_enter": {
            "measurable": True,
            "publishable": True,
            "operational": False,
        },
        "blocking": [
            {
                "level": "BLOCK",
                "facet": "reset_policy",
                "title": "No reset policy defined for operational experience",
            }
        ],
        "warnings": [],
    }
import pytest

@pytest.fixture
def sensor_no_compatible_target_expected():
    return {
        "can_enter": {
            "measurable": True,
            "publishable": True,
            "operational": False,
        },
        "blocking": [
    {
        "level": "BLOCK",
        "facet": "reset_policy",
        "title": "No reset policy defined for operational experience",
    }
],

        "warnings": [],
        "facet_status": {
            "frameworks": "green",
            "dimensions": "green",
            "anchors": "green",
            "sensors": "green",
            "targets": "red",
            "constraints": "green",
        },
    }
