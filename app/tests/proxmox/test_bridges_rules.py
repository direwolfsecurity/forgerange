# Pure rules for deciding which Proxmox bridges may join the session pool.
# No DB, no network.

import pytest

from app.services.bridges import (
    bridges_in_config,
    is_bridge,
    is_management,
    registrable,
)


@pytest.mark.parametrize("t, want", [("bridge", True), ("OVSBridge", True),
                                     ("eth", False), ("bond", False), (None, False)])
def test_is_bridge(t, want):
    assert is_bridge({"iface": "x", "type": t}) is want


def test_a_bridge_carrying_an_address_or_gateway_is_management():
    assert is_management({"iface": "vmbr0", "address": "192.168.100.71"}) is True
    assert is_management({"iface": "vmbr0", "cidr": "192.168.100.71/24"}) is True
    assert is_management({"iface": "vmbr0", "gateway": "192.168.100.1"}) is True
    assert is_management({"iface": "vmbr0", "address6": "fd00::1"}) is True


def test_an_address_less_bridge_is_not_management():
    assert is_management({"iface": "vmbr1_p01", "address": None, "cidr": None}) is False
    assert is_management({"iface": "privLab", "bridge_ports": ""}) is False


def test_qemu_and_lxc_nic_lines_are_parsed():
    cfg = {
        "name": "vm",
        "net0": "virtio=BC:24:11:AA:BB:CC,bridge=privLab,firewall=1",
        "net1": "e1000=DE:AD:BE:EF:00:01,bridge=vmbr0",
        "net2": "name=eth0,bridge=vmbr1_p01,ip=dhcp",
        "memory": "2048",
    }
    assert bridges_in_config(cfg) == {"privLab", "vmbr0", "vmbr1_p01"}


def test_a_guest_with_no_nics_attaches_to_nothing():
    assert bridges_in_config({"name": "x", "memory": "1"}) == set()
    assert bridges_in_config({"net0": "virtio=AA:BB"}) == set()  # no bridge= field


def test_a_free_bridge_is_registrable():
    assert registrable(management=False, in_pool=False, marked=[], verified=True) == (True, None)


@pytest.mark.parametrize(
    "kw, word",
    [
        (dict(management=True, in_pool=False, marked=[], verified=True), "management"),
        (dict(management=False, in_pool=True, marked=[], verified=True), "already"),
        (dict(management=False, in_pool=False, marked=["Win2022AD"], verified=True), "Win2022AD"),
        (dict(management=False, in_pool=False, marked=[], verified=False), "verify"),
    ],
)
def test_reasons_for_refusal(kw, word):
    ok, reason = registrable(**kw)
    assert ok is False and word in reason
