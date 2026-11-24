# An experience with a difficulty profile gets its infrastructure (network,
# participant, sensor, targets) from the profile's `base` block, so there is one
# source of truth. Experiences without one keep using metadata_json.infrastructure.

from types import SimpleNamespace

import pytest

from runtime.config_loader import ConfigLoader, InfrastructureConfigError

LEGACY = {
    "network_segment": "vmbr1_p01",
    "participant_profile": "kali_standard",
    "sensor_profile": "zeek-bridge-ens19",
    "targets": ["ssh_2222"],
}


def _infra(metadata):
    loader = ConfigLoader.__new__(ConfigLoader)  # skip the DB load
    loader.experience = SimpleNamespace(metadata_json=metadata)
    return loader._extract_infrastructure()


def test_a_profile_supplies_the_infrastructure():
    assert _infra({"profile": "network_service_identification"}) == LEGACY


def test_the_legacy_infrastructure_block_still_works():
    assert _infra({"infrastructure": LEGACY}) == LEGACY


def test_the_profile_wins_when_both_are_present():
    other = {**LEGACY, "targets": ["something_else"]}
    got = _infra({"profile": "network_service_identification", "infrastructure": other})
    assert got["targets"] == ["ssh_2222"]


def test_neither_is_an_error():
    with pytest.raises(InfrastructureConfigError, match="profile"):
        _infra({})


def test_an_unusable_profile_is_a_configuration_error_not_a_crash():
    with pytest.raises(InfrastructureConfigError, match="no profile"):
        _infra({"profile": "does_not_exist"})
