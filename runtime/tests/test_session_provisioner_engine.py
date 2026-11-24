# D4: the provisioner runs the transform engine. prepare() before any VM exists
# (so an impossible level costs nothing), apply() after the VMs are started and
# before the sensor, every engine event committed as it is written, and any
# failure going through the existing teardown with the reason recorded.

from datetime import datetime
from uuid import uuid4

import pytest

from runtime.session_allocator import (
    AllocatedSensor,
    AllocatedVM,
    ReservedNetworkBridge,
    SessionAllocation,
)
from runtime.session_provisioner import SessionProvisioner
from runtime.tests.fakes import FakeProxmoxClient, FakeTrafficMirrorManager, FakeUnitOfWork
from runtime.transform_engine import EngineError, HostInfo

FRAMING = {"experience_key": "k", "descriptor_hash": "h", "transforms": []}


def _template(vmid):
    return {
        "vmid": vmid, "name": f"tmpl-{vmid}", "template": 1,
        "config": {"scsi0": f"local-lvm:vm-{vmid}-disk-0,size=32G",
                   "ide2": f"local-lvm:vm-{vmid}-cloudinit,media=cloudinit"},
    }


def _allocation(session_id):
    vm = lambda role, tpl, name, ip: AllocatedVM(  # noqa: E731
        role=role, template_name=tpl, new_name=name, static_ip=ip, hostname=name,
        netmask="255.255.255.0", gateway="10.0.0.1", reset_policy=False)
    return SessionAllocation(
        session_id=session_id, experience_id=uuid4(), participant_id=uuid4(),
        proxmox_node_id=uuid4(), allocated_at=datetime.now(),
        network_bridge=ReservedNetworkBridge(id=uuid4(), proxmox_node_id=uuid4(), name="vmbr101"),
        segment_name="seg-1", network_cidr="10.0.0.0/24", gateway="10.0.0.1",
        participant=vm("participant", "participant-tmpl", "sess-participant", "10.0.0.10"),
        targets=[vm("target", "target-tmpl", "sess-target", "10.0.0.20")],
        sensor=AllocatedSensor(template_name="sensor-tmpl", interface="eth1",
                               attach_on_start=True, management_dhcp=True),
    )


class FakeEngine:
    def __init__(self, log, *, prepare_error=None, apply_error=None, emit=True):
        self.log, self.prepare_error, self.apply_error, self.emit = log, prepare_error, apply_error, emit
        self.prepared, self.applied = [], []

    def prepare(self, framing):
        self.log.append("engine.prepare")
        if self.prepare_error:
            raise self.prepare_error
        self.prepared.append(framing)
        return "PREPARED"

    def apply(self, prepared, *, client, node_hostname, hosts, record):
        self.log.append("engine.apply")
        self.applied.append((prepared, node_hostname, hosts))
        if self.emit:
            record("guest_ready", {"host": "target-01"})
        if self.apply_error:
            raise self.apply_error
        record("framing_applied", {"hosts": {}})
        return {}


@pytest.fixture
def world(monkeypatch):
    log = []
    proxmox = FakeProxmoxClient(templates={
        "participant-tmpl": _template(1), "target-tmpl": _template(2), "sensor-tmpl": _template(3)})
    uow = FakeUnitOfWork()
    allocation = _allocation(uuid4())
    uow.sessions.seed(session_id=allocation.session_id, state="starting")

    real_start = proxmox.start_vm
    proxmox.start_vm = lambda vmid, **kw: (log.append("start_vm"), real_start(vmid, **kw))[1]
    real_clone = proxmox.clone_vm
    proxmox.clone_vm = lambda **kw: (log.append("clone_vm"), real_clone(**kw))[1]
    monkeypatch.setattr(SessionProvisioner, "_bring_up_sensor_and_enable_capture",
                        lambda self, **kw: (log.append("sensor"), kw["results"])[1])
    # The provisioner's teardown has no injection point for its mirror manager, so
    # without this a failure after all three VMs exist would SSH to a real host.
    monkeypatch.setattr("runtime.session_teardown.TrafficMirrorManager",
                        lambda proxmox_host=None: FakeTrafficMirrorManager())

    # one shared timeline of events and commits
    real_record, real_commit = uow.session_events.record_event, uow.commit
    uow.session_events.record_event = lambda *a, **kw: (log.append(f"event:{a[1]}"), real_record(*a, **kw))[1]
    uow.commit = lambda: (log.append("commit"), real_commit())[1]
    return log, proxmox, uow, allocation


def _provision(world, engine, framing=FRAMING):
    log, proxmox, uow, allocation = world
    if framing is not None:
        uow.sessions.framing[allocation.session_id] = framing
    return SessionProvisioner(uow=uow, proxmox_client=proxmox, transform_engine=engine).provision(allocation)


def test_without_an_engine_nothing_changes(world):
    log, _, uow, allocation = world
    SessionProvisioner(uow=uow, proxmox_client=world[1]).provision(allocation)
    assert uow.sessions.rows[allocation.session_id].state == "running"
    assert not any(l.startswith("event:") for l in log)


def test_prepare_runs_before_anything_is_cloned(world):
    log, *_ = world
    engine = FakeEngine(log)
    _provision(world, engine)
    assert log.index("engine.prepare") < log.index("clone_vm")


def test_apply_runs_after_the_vms_start_and_before_the_sensor(world):
    log, *_ = world
    _provision(world, FakeEngine(log))
    assert log.index("start_vm") < log.index("engine.apply") < log.index("sensor")


def test_hosts_are_mapped_from_the_cloned_target_vms_by_position(world):
    log, proxmox, uow, allocation = world
    engine = FakeEngine(log)
    _provision(world, engine)
    prepared, node, hosts = engine.applied[0]
    assert prepared == "PREPARED" and node == "pve-test"
    assert hosts == {"target-01": HostInfo(vmid=1001, ip="10.0.0.20")}


def test_every_event_is_committed_as_soon_as_it_is_written(world):
    log, *_ = world
    _provision(world, FakeEngine(log))
    for i, entry in enumerate(log):
        if entry.startswith("event:"):
            assert log[i + 1] == "commit", f"{entry} was not committed immediately: {log[i:i+3]}"


def test_events_are_recorded_as_system_actions(world):
    log, _, uow, allocation = world
    _provision(world, FakeEngine(log))
    events = uow.session_events.list_for_session(allocation.session_id)
    assert {e.event_type for e in events} == {"guest_ready", "framing_applied"}
    assert all(e.actor_type == "system" for e in events)


def test_a_session_with_no_framing_does_not_involve_the_engine(world):
    log, _, uow, allocation = world
    engine = FakeEngine(log)
    _provision(world, engine, framing=None)
    assert engine.prepared == [] and engine.applied == []
    assert uow.sessions.rows[allocation.session_id].state == "running"


# --- failure -----------------------------------------------------------------------------------------

def test_a_refused_level_costs_nothing_and_says_why(world):
    log, proxmox, uow, allocation = world
    engine = FakeEngine(log, prepare_error=EngineError("this level cannot be built: nftables"))
    with pytest.raises(EngineError, match="nftables"):
        _provision(world, engine)
    assert proxmox.clone_calls == [] and proxmox.destroy_calls == []
    assert uow.sessions.rows[allocation.session_id].state == "error"
    failed = [e for e in uow.session_events.list_for_session(allocation.session_id)
              if e.event_type == "error"]
    assert failed and "nftables" in failed[0].metadata_json["detail"]
    assert failed[0].metadata_json["stage"] == "provisioning"


def test_a_failed_build_tears_everything_down_and_keeps_the_engines_events(world):
    log, proxmox, uow, allocation = world
    engine = FakeEngine(log, apply_error=EngineError("service on target-01: sshd would not start"))
    with pytest.raises(EngineError, match="sshd would not start"):
        _provision(world, engine)
    assert len(proxmox.destroy_calls) == 3  # participant, target and sensor were all cloned
    assert uow.sessions.rows[allocation.session_id].state == "error"
    kinds = [e.event_type for e in uow.session_events.list_for_session(allocation.session_id)]
    assert "guest_ready" in kinds and "error" in kinds and "framing_applied" not in kinds
    assert "sensor" not in log  # never reached


def test_recording_the_failure_is_best_effort(world):
    log, proxmox, uow, allocation = world
    uow.session_events = None  # an older unit of work without events
    engine = FakeEngine(log, prepare_error=EngineError("nope"), emit=False)
    with pytest.raises(EngineError, match="nope"):  # the original error still surfaces
        _provision(world, engine)
    assert uow.sessions.rows[allocation.session_id].state == "error"
