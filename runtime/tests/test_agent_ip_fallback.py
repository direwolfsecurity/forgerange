from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from runtime.session_provisioner import SessionProvisioner
from runtime.tests.fakes import FakeProxmoxClient, FakeUnitOfWork


def _template(vmid, *, with_cloudinit_drive: bool):
    config = {"scsi0": f"local-lvm:vm-{vmid}-disk-0,size=32G"}
    if with_cloudinit_drive:
        config["ide2"] = "local-lvm:vm-101-cloudinit,media=cloudinit"
    return {
        "vmid": vmid,
        "name": f"tmpl-{vmid}",
        "template": 1,
        "config": config,
    }


def _fake_allocation():
    return SimpleNamespace(
        session_id=uuid4(),
        proxmox_node_id=uuid4(),
        network_bridge=SimpleNamespace(name="vmbr101"),
    )


def _planned_vms():
    return [
        {
            "role": "participant",
            "template_name": "participant-tmpl",
            "vm_name": "sess-participant",
            "assigned_ip": "10.13.13.10",
            "hostname": "sess-participant",
            "netmask": "255.255.255.0",
            "gateway": "10.13.13.1",
            "kind": "participant",
        },
        {
            "role": "sensor",
            "template_name": "sensor-tmpl",
            "vm_name": "sess-sensor",
            "assigned_ip": None,
            "hostname": "sess-sensor",
            "netmask": None,
            "gateway": None,
            "kind": "sensor",
        },
    ]


def _run_clone_loop(provisioner, allocation):
    results = []
    start_queue = []
    allocation_ids_by_role = {}
    agent_ip_fallbacks = []
    provisioner._clone_and_configure_vms(
        allocation=allocation,
        node_hostname="pve-test",
        planned_vms=_planned_vms(),
        results=results,
        start_queue=start_queue,
        allocation_ids_by_role=allocation_ids_by_role,
        agent_ip_fallbacks=agent_ip_fallbacks,
    )
    return results, agent_ip_fallbacks


def test_no_cloudinit_drive_flags_participant_for_agent_fallback():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1, with_cloudinit_drive=False),
            "sensor-tmpl": _template(2, with_cloudinit_drive=False),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    results, agent_ip_fallbacks = _run_clone_loop(provisioner, _fake_allocation())

    participant_result = next(r for r in results if r.role == "participant")
    assert participant_result.needs_agent_ip_fallback is True
    assert len(agent_ip_fallbacks) == 1
    assert agent_ip_fallbacks[0]["ip_address"] == "10.13.13.10"
    assert agent_ip_fallbacks[0]["prefix"] == 24
    assert agent_ip_fallbacks[0]["gateway"] == "10.13.13.1"


def test_cloudinit_drive_present_skips_agent_fallback():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1, with_cloudinit_drive=True),
            "sensor-tmpl": _template(2, with_cloudinit_drive=False),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    results, agent_ip_fallbacks = _run_clone_loop(provisioner, _fake_allocation())

    participant_result = next(r for r in results if r.role == "participant")
    assert participant_result.needs_agent_ip_fallback is False
    assert agent_ip_fallbacks == []


def test_sensor_never_flagged_regardless_of_cloudinit_drive():
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1, with_cloudinit_drive=True),
            "sensor-tmpl": _template(2, with_cloudinit_drive=False),
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    results, agent_ip_fallbacks = _run_clone_loop(provisioner, _fake_allocation())

    sensor_result = next(r for r in results if r.role == "sensor")
    assert sensor_result.needs_agent_ip_fallback is False


def test_apply_agent_ip_fallback_execs_correct_interface_and_ip():
    proxmox = FakeProxmoxClient(
        guest_interfaces={
            5000: [
                {"name": "lo"},
                {"name": "ens18"},
            ]
        },
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    specs = [
        {
            "vmid": 5000,
            "ip_address": "10.13.13.10",
            "prefix": 24,
            "gateway": "10.13.13.1",
        }
    ]

    provisioner._apply_agent_ip_fallback(specs=specs, node_hostname="pve-test")

    assert len(proxmox.guest_exec_calls) == 1
    call = proxmox.guest_exec_calls[0]
    assert call["vmid"] == 5000
    command = call["command"]
    assert command[:2] == ["/bin/bash", "-c"]
    script = command[2]
    assert "ens18" in script
    assert "10.13.13.10/24" in script
    assert "10.13.13.1" in script


def test_apply_agent_ip_fallback_skips_loopback_interface():
    proxmox = FakeProxmoxClient(
        guest_interfaces={6000: [{"name": "lo"}, {"name": "eth7"}]},
    )
    uow = FakeUnitOfWork()
    provisioner = SessionProvisioner(uow=uow, proxmox_client=proxmox)

    specs = [
        {"vmid": 6000, "ip_address": "10.0.0.5", "prefix": 24, "gateway": None}
    ]

    provisioner._apply_agent_ip_fallback(specs=specs, node_hostname="pve-test")

    script = proxmox.guest_exec_calls[0]["command"][2]
    assert "eth7" in script
    assert " lo " not in script
