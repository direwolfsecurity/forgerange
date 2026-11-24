from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from runtime.session_allocator import (
    AllocatedSensor,
    AllocatedVM,
    NoAvailableNetworkBridgeError,
    ReservedNetworkBridge,
    SessionAllocation,
)
from runtime.session_worker import SessionWorker
from runtime.tests.fakes import FakeProxmoxClient, FakeUnitOfWork


def _template(vmid, *, storage="local-lvm"):
    return {
        "vmid": vmid,
        "name": f"tmpl-{vmid}",
        "template": 1,
        "config": {"scsi0": f"{storage}:vm-{vmid}-disk-0,size=32G"},
    }


def _allocation_for(session_record):
    return SessionAllocation(
        session_id=session_record.id,
        experience_id=session_record.experience_id,
        participant_id=session_record.participant_id,
        proxmox_node_id=session_record.proxmox_node_id,
        allocated_at=datetime.now(),
        network_bridge=ReservedNetworkBridge(
            id=uuid4(), proxmox_node_id=session_record.proxmox_node_id, name="vmbr101"
        ),
        segment_name="seg-1",
        network_cidr="10.0.0.0/24",
        gateway="10.0.0.1",
        participant=AllocatedVM(
            role="participant",
            template_name="participant-tmpl",
            new_name="sess-participant",
            static_ip="10.0.0.10",
            hostname="sess-participant",
            netmask="255.255.255.0",
            gateway="10.0.0.1",
            reset_policy=False,
        ),
        targets=[],
        sensor=AllocatedSensor(
            template_name="sensor-tmpl",
            interface="eth1",
            attach_on_start=True,
            management_dhcp=True,
        ),
    )


class FakeAllocatorSucceeds:
    def __init__(self):
        self.calls = []

    def allocate_for_existing_session(self, session_record):
        self.calls.append(session_record.id)
        return _allocation_for(session_record)


class FakeAllocatorFailsBeforeProvision:
    def allocate_for_existing_session(self, session_record):
        raise NoAvailableNetworkBridgeError("no bridge available for this test")


class FakeProvisionerSucceeds:
    """
    Stands in for the real SessionProvisioner for the "success" test — the
    real one's success path goes through ZeekProvisioner/TrafficMirrorManager,
    which make real SSH calls with no injection point (unlike
    SessionTeardownService's mirror_manager), so it's untestable via fakes
    past clone/configure. This fake just proves run_once() calls provision()
    with the right allocation and considers the claim handled.
    """

    def __init__(self, uow):
        self.uow = uow
        self.calls = []

    def provision(self, allocation):
        self.calls.append(allocation)
        self.uow.sessions.mark_running(allocation.session_id)
        self.uow.commit()


def _proxmox_with_templates():
    return FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "sensor-tmpl": _template(2),
        },
    )


def test_run_once_returns_false_when_nothing_queued():
    uow = FakeUnitOfWork()
    worker = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=_proxmox_with_templates,
        node_id=uuid4(),
        allocator_factory=lambda u: FakeAllocatorSucceeds(),
    )

    assert worker.run_once() is False


def test_run_once_claims_and_provisions_successfully():
    uow = FakeUnitOfWork()
    node_id = uuid4()
    queued = uow.sessions.seed(state="queued", proxmox_node_id=node_id)
    proxmox = _proxmox_with_templates()
    fake_allocator = FakeAllocatorSucceeds()
    fake_provisioners = []

    def provisioner_factory(u, p):
        fp = FakeProvisionerSucceeds(u)
        fake_provisioners.append(fp)
        return fp

    worker = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=lambda: proxmox,
        node_id=node_id,
        allocator_factory=lambda u: fake_allocator,
        provisioner_factory=provisioner_factory,
    )

    result = worker.run_once()

    assert result is True
    assert fake_allocator.calls == [queued.id]
    assert len(fake_provisioners) == 1
    assert fake_provisioners[0].calls[0].session_id == queued.id
    # A running session still holds its slot (only starting/running/
    # stopping count as active) — this test's point is that run_once()
    # reaches provision() with the right allocation and drives it to
    # completion, not that the slot frees on success (it doesn't, by design;
    # the cap tracks concurrently-active sessions, not just in-flight ones).
    assert uow.sessions.rows[queued.id].state == "running"


def test_run_once_frees_slot_on_provisioning_failure():
    uow = FakeUnitOfWork()
    node_id = uuid4()
    queued = uow.sessions.seed(state="queued", proxmox_node_id=node_id)
    # fail_clone_after=0 -> the very first clone_vm call raises, so
    # provision() hits its own internal except-block teardown path.
    proxmox = FakeProxmoxClient(
        templates={
            "participant-tmpl": _template(1),
            "sensor-tmpl": _template(2),
        },
        fail_clone_after=0,
    )
    fake_allocator = FakeAllocatorSucceeds()

    worker = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=lambda: proxmox,
        node_id=node_id,
        allocator_factory=lambda u: fake_allocator,
    )

    result = worker.run_once()

    assert result is True
    assert uow.sessions.rows[queued.id].state == "error"
    # Slot freed: a second queued session for the same node can now claim.
    second = uow.sessions.seed(state="queued", proxmox_node_id=node_id)
    fake_allocator_2 = FakeAllocatorSucceeds()
    worker2 = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=_proxmox_with_templates,
        node_id=node_id,
        allocator_factory=lambda u: fake_allocator_2,
        provisioner_factory=lambda u, p: FakeProvisionerSucceeds(u),
    )
    assert worker2.run_once() is True
    assert fake_allocator_2.calls == [second.id]


def test_run_once_frees_slot_on_pre_provision_failure():
    uow = FakeUnitOfWork()
    node_id = uuid4()
    queued = uow.sessions.seed(state="queued", proxmox_node_id=node_id)

    worker = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=_proxmox_with_templates,
        node_id=node_id,
        allocator_factory=lambda u: FakeAllocatorFailsBeforeProvision(),
    )

    result = worker.run_once()

    assert result is True
    assert uow.sessions.rows[queued.id].state == "error"
    assert uow.network_bridges.released_for_session == [queued.id]


def test_run_once_respects_cap_leaves_session_queued():
    uow = FakeUnitOfWork()
    node_id = uuid4()
    uow.sessions.max_concurrent_by_node[node_id] = 1
    uow.sessions.seed(state="running", proxmox_node_id=node_id)
    queued = uow.sessions.seed(state="queued", proxmox_node_id=node_id)

    worker = SessionWorker(
        uow_factory=lambda: uow,
        proxmox_client_factory=_proxmox_with_templates,
        node_id=node_id,
        allocator_factory=lambda u: FakeAllocatorSucceeds(),
    )

    assert worker.run_once() is False
    assert uow.sessions.rows[queued.id].state == "queued"


def test_the_default_provisioner_is_wired_with_the_transform_engine():
    from uuid import uuid4

    from runtime.session_worker import SessionWorker
    from runtime.transform_engine import TransformEngine

    worker = SessionWorker(
        uow_factory=lambda: None, proxmox_client_factory=lambda: None, node_id=uuid4()
    )
    provisioner = worker.provisioner_factory(object(), object())
    assert isinstance(provisioner.engine, TransformEngine)
