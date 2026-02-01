from validation.engine import validate_experience
from .helpers import experience, dimension, sensor_support_map
def test_dimension_without_sensor_blocks_measurable():
    """
    Golden rule:
    If an experience declares a dimension with no supporting sensor,
    it cannot enter Measurable.
    """

    authoring_state = {
        "frameworks": ["mitre"],
        "dimensions": [{"key": "speed"}],
        "anchors": [{"id": "a1"}],
        "sensors": [],
        "constraints": [],
        "targets": [],
        "reset_policy": None,
        "capabilities": [],
        "cves": [],
    }

    result = validate_experience(authoring_state)

    assert result["can_enter"]["measurable"] is False
    assert any(b["facet"] == "sensors" for b in result["blocking"])
