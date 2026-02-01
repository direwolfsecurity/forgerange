import pytest
from uuid import uuid4

@pytest.fixture
def empty_experience():
    """
    CASE 01 — Empty Draft
    """
    return {
        "frameworks": [],
        "capabilities": [],
        "dimensions": [],
        "anchors": [],
        "sensors": [],
        "constraints": [],
        "targets": [],
        "cves": [],
    }
@pytest.fixture
def measurable_minimum_experience():
    """
    CASE 05 — Measurable Minimum
    """
    return {
        "frameworks": [
            {"framework_id": "mitre_attack", "version": "14.1"}
        ],
        "dimensions": ["speed"],
        "anchors": [
            {
                "id": str(uuid4()),
                "name": "Initial foothold",
                "dimension": "speed",
                "rules": [
                    {
                        "rule_type": "deterministic",
                        "expression": "t_anchor - t_start <= 300",
                        "explanation": "Anchor asserted within 5 minutes",
                    }
                ],
            }
        ],
        "sensors": [
            {
                "id": str(uuid4()),
                "sensor_type": "host_exec",
                "supported_dimensions": ["speed"],
                "assumptions": "Execution timestamps are reliable",
                "confidence_ceiling": 0.85,
            }
        ],
        "constraints": [],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def framework_only_experience():
    """
    CASE_02: Framework bound, but no dimensions, anchors, or sensors.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": [],
        "anchors": [],
        "capabilities": [],
        "sensors": [],
        "constraints": [],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def dimension_no_anchor_experience():
    """
    CASE_03:
    Framework + dimension declared, but no anchors.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["technique_execution"],
        "anchors": [],
        "capabilities": [],
        "sensors": [],
        "constraints": [],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def anchor_no_sensor_experience():
    """
    CASE_04:
    Framework + dimension + anchor declared, but no sensors.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["technique_execution"],
        "anchors": ["process_start"],
        "capabilities": [],
        "sensors": [],
        "constraints": [],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def sensor_no_constraints_experience():
    """
    CASE_05:
    Framework + dimension + anchor + sensor declared, but no constraints.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["technique_execution"],
        "anchors": ["process_start"],
        "capabilities": [],
        "sensors": ["syscall_trace"],
        "constraints": [],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def constraints_no_targets_experience():
    """
    CASE_06:
    Framework + dimension + anchor + sensor + constraints declared,
    but no targets.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["technique_execution"],
        "anchors": ["process_start"],
        "capabilities": [],
        "sensors": ["syscall_trace"],
        "constraints": ["timebox_5m"],
        "targets": [],
        "cves": [],
    }

@pytest.fixture
def targets_no_reset_policy_experience():
    """
    CASE_07:
    Fully publishable experience, but no reset / persistence policy.
    """

    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["technique_execution"],
        "anchors": ["process_start"],
        "capabilities": [],
        "sensors": ["syscall_trace"],
        "constraints": ["timebox_5m"],
        "targets": ["vm_linux_01"],
        # intentionally missing:
        # "reset_policy"
        "cves": [],
    }
import pytest

@pytest.fixture
def sensor_no_compatible_target_experience():
    return {
        "frameworks": ["mitre_attack"],
        "dimensions": ["execution"],
        "anchors": [
            {
                "dimension": "execution",
                "anchor_key": "process_exec",
            }
        ],
        "sensors": [
            {
                "sensor_key": "syscall_trace",
                "dimension": "execution",
            }
        ],
        "targets": [
            {
                "name": "External Web Server",
                "target_type": "external",
                "services": [
                    {"protocol": "http", "port": 80}
                ],
            }
        ],
        "constraints": ["timeboxed"],
    }
