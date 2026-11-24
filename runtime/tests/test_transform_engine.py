# D4: the transform engine. Runs a session's recorded transforms against its VMs:
# gate on the guest being ready, apply each step through the ssh adapter, record
# an event for every step, and finish with the deployed facts. The executor and
# the adapter are fakes; planning is real (the shipped profile and manifests).

import json

import pytest

from app.services.experience_profile import resolve
from app.services.session_framing import load_descriptors
from runtime.guest_agent import AgentNotReady, GuestAgentError, Settle
from runtime.ssh_adapter import FirewallFacts, ServiceFacts, TransformFailed
from runtime.transform_engine import (
    EXECUTABLE_KINDS,
    EngineError,
    HostInfo,
    TransformEngine,
    check_feasible,
)
from app.services.transform_plan import TemplateManifest

KEY = "network_service_identification"
CAPABLE = {"ubuntu-ssh": TemplateManifest(
    name="ubuntu-ssh", agent=True, service_type="ssh", default_port=22,
    baseline="masked", tools=frozenset({"nftables", "curl"}))}


def _snapshot(level):
    profile, scales = load_descriptors(KEY)
    return resolve(profile, scales, perspective="offensive", level=level)


def _custom(transforms):
    return {"experience_key": KEY, "descriptor_hash": "h", "transforms": transforms}


class FakeExecutor:
    def __init__(self, settle="done", agent_error=None):
        self.calls, self.settle, self.agent_error = [], settle, agent_error

    def wait_for_agent(self, vmid, *, timeout_s=240):
        self.calls.append(("agent", vmid))
        if self.agent_error:
            raise self.agent_error

    def wait_until_settled(self, vmid, *, timeout_s=300):
        self.calls.append(("settle", vmid))
        return Settle(self.settle, f"status: {self.settle}")


class FakeAdapter:
    def __init__(self, executor, fail=None):
        self.calls, self.fail = [], fail

    def ensure_service(self, vmid, *, port, banner):
        self.calls.append(("service", vmid, port, banner))
        if self.fail:
            raise self.fail
        return ServiceFacts(port=port, banner=banner, listening=(53, port))

    def apply_firewall(self, vmid, rules, *, service_ports):
        self.calls.append(("firewall", vmid, tuple(service_ports), len(rules)))
        return FirewallFacts(rules=len(rules), drop_rules=sum(r["action"] == "drop" for r in rules))


def _engine(adapter_fail=None, settle="done", agent_error=None, manifests=None):
    holder = {}

    def exfac(client, node):
        holder["ex"] = FakeExecutor(settle=settle, agent_error=agent_error)
        return holder["ex"]

    def adfac(executor):
        holder["ad"] = FakeAdapter(executor, fail=adapter_fail)
        return holder["ad"]

    eng = TransformEngine(executor_factory=exfac, adapter_factory=adfac, manifests=manifests)
    return eng, holder


HOSTS = {"target-01": HostInfo(vmid=108, ip="10.13.13.50")}


def _apply(eng, snapshot, hosts=None):
    events = []
    prepared = eng.prepare(snapshot)
    facts = eng.apply(prepared, client=object(), node_hostname="pve18",
                      hosts=HOSTS if hosts is None else hosts,
                      record=lambda t, md: events.append((t, md)))
    return facts, events


# --- what can be built today ----------------------------------------------------------------------

def test_only_the_service_and_firewall_steps_are_executable_so_far():
    assert EXECUTABLE_KINDS == {"ensure_service", "firewall"}


def test_levels_one_and_two_are_feasible_now():
    assert check_feasible(_snapshot("novice")) == []
    assert check_feasible(_snapshot("advanced_beginner")) == []


def test_higher_levels_are_refused_with_the_reasons():
    competent = " | ".join(check_feasible(_snapshot("competent")))
    assert "add_host" in competent and "not implemented" in competent
    expert = " | ".join(check_feasible(_snapshot("expert")))
    assert "nftables" in expert and "add_host" in expert and "noise" in expert


def test_prepare_raises_with_every_problem():
    eng, _ = _engine()
    with pytest.raises(EngineError) as e:
        eng.prepare(_snapshot("expert"))
    assert len(e.value.problems) >= 3


# --- applying -----------------------------------------------------------------------------------------

def test_novice_brings_the_service_up_on_its_default_port_and_records_it():
    eng, h = _engine()
    facts, events = _apply(eng, _snapshot("novice"))
    assert [e[0] for e in events] == ["guest_ready", "transform_applied", "framing_applied"]
    assert h["ad"].calls == [("service", 108, 22, None)]
    assert facts["hosts"]["target-01"] == {
        "vmid": 108, "ip": "10.13.13.50", "port": 22, "banner": None, "listening": [22, 53]}
    assert events[-1][1]["descriptor_hash"] == _snapshot("novice")["descriptor_hash"]


def test_advanced_beginner_moves_the_port():
    eng, h = _engine()
    facts, _ = _apply(eng, _snapshot("advanced_beginner"))
    assert h["ad"].calls == [("service", 108, 2222, None)]
    assert facts["hosts"]["target-01"]["port"] == 2222


def test_the_guest_is_gated_on_the_agent_and_boot_before_any_step():
    eng, h = _engine()
    _apply(eng, _snapshot("novice"))
    assert h["ex"].calls == [("agent", 108), ("settle", 108)]


def test_a_cloud_init_error_is_reported_but_does_not_stop_the_build():
    eng, _ = _engine(settle="error")
    facts, events = _apply(eng, _snapshot("novice"))
    assert events[0][1]["settle_state"] == "error"
    assert events[-1][0] == "framing_applied" and facts["hosts"]


def test_a_firewall_is_applied_after_the_service_and_told_the_service_port(monkeypatch):
    monkeypatch.setattr("runtime.transform_engine.EXECUTABLE_KINDS", {"ensure_service", "firewall"})
    eng, h = _engine(manifests=CAPABLE)
    t = [
        {"op": "service_port", "target": "target-01", "port": 2222},
        {"op": "firewall", "rules": [{"action": "drop", "proto": "icmp"},
                                      {"action": "drop", "proto": "tcp", "except_ports": [2222]}]},
    ]
    facts, events = _apply(eng, _custom(t))
    assert h["ad"].calls == [("service", 108, 2222, None), ("firewall", 108, (2222,), 2)]
    assert [e[0] for e in events] == ["guest_ready", "transform_applied", "transform_applied", "framing_applied"]
    assert facts["firewall"] == {"rules": 2, "drop_rules": 2}


def test_even_with_no_transforms_the_service_is_started_on_its_default_port():
    # The baseline template ships sshd masked, so a bare target would be dead.
    eng, h = _engine()
    facts, events = _apply(eng, _custom([]))
    assert h["ad"].calls == [("service", 108, 22, None)]
    assert events[-1][0] == "framing_applied"


# --- failure -----------------------------------------------------------------------------------------------

def test_a_failed_step_is_recorded_with_its_reason_then_raised():
    eng, _ = _engine(adapter_fail=TransformFailed("ssh", "sshd would not start: boom"))
    events = []
    prepared = eng.prepare(_snapshot("novice"))
    with pytest.raises(EngineError, match="sshd would not start"):
        eng.apply(prepared, client=object(), node_hostname="pve18", hosts=HOSTS,
                  record=lambda t, md: events.append((t, md)))
    kinds = [e[0] for e in events]
    assert kinds[-1] == "transform_failed" and "framing_applied" not in kinds
    assert events[-1][1]["target"] == "target-01" and "boom" in events[-1][1]["detail"]


def test_an_agent_that_never_answers_is_recorded_and_no_step_runs():
    eng, h = _engine(agent_error=AgentNotReady("VM 108: is qemu-guest-agent installed?"))
    events = []
    prepared = eng.prepare(_snapshot("novice"))
    with pytest.raises(EngineError, match="qemu-guest-agent"):
        eng.apply(prepared, client=object(), node_hostname="pve18", hosts=HOSTS,
                  record=lambda t, md: events.append((t, md)))
    assert [e[0] for e in events] == ["guest_not_ready"]
    assert h["ad"].calls == []


def test_a_generic_agent_error_is_also_a_recorded_engine_failure():
    eng, _ = _engine(adapter_fail=GuestAgentError("agent call failed on VM 108: 500"))
    with pytest.raises(EngineError, match="500"):
        _apply(eng, _snapshot("novice"))


def test_a_missing_vm_for_a_target_is_refused_before_any_guest_call():
    eng, h = _engine()
    with pytest.raises(EngineError, match="target-01"):
        _apply(eng, _snapshot("novice"), hosts={})
    assert "ex" not in h


def test_every_event_is_json_serialisable():
    eng, _ = _engine()
    _, events = _apply(eng, _snapshot("advanced_beginner"))
    for _, md in events:
        json.dumps(md)


# --- the event types must be ones the database accepts -------------------------------------------

def test_every_event_the_engine_writes_is_an_allowed_database_event_type():
    from runtime.tests.fakes import DB_EVENT_TYPES
    from runtime.transform_engine import ENGINE_EVENT_TYPES

    assert ENGINE_EVENT_TYPES <= DB_EVENT_TYPES

    seen = set()
    for level in ("novice", "advanced_beginner"):
        eng, _ = _engine()
        _, events = _apply(eng, _snapshot(level))
        seen |= {t for t, _ in events}
    eng, _ = _engine(agent_error=AgentNotReady("x"))
    try:
        _apply(eng, _snapshot("novice"))
    except EngineError:
        pass
    seen |= {"guest_not_ready", "transform_failed"}  # the failure paths, covered above
    assert seen <= ENGINE_EVENT_TYPES


def test_the_fake_event_store_rejects_an_unlisted_type_like_the_database_does():
    from uuid import uuid4

    from runtime.tests.fakes import FakeSessionEventRepository

    with pytest.raises(ValueError, match="event_type_check"):
        FakeSessionEventRepository().record_event(uuid4(), "provision_failed")
