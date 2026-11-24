# runtime/transform_engine.py
#
# D4 of the transform engine (docs/design/transform_engine.md): run a session's
# RECORDED transforms against its VMs. prepare() plans and refuses early (before
# any VM exists); apply() gates on each guest being ready, applies every step
# through the ssh adapter, records an event per step, and finishes with the
# deployed facts (what is actually listening where) so the report and anchors
# can rely on what was really built.
#
# It is driven by the snapshot stored on the session (immutable), never by the
# profile files directly, so what the report cites is what was deployed.
#
# Events go through `record(event_type, metadata)`. The caller must COMMIT each
# one: the provisioner's failure path rolls back, which would otherwise erase the
# evidence of why a build failed.

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from app.services.experience_profile import DescriptorError
from app.services.session_framing import load_descriptors
from app.services.transform_plan import (
    Plan,
    PlanError,
    TemplateManifest,
    load_manifests,
    load_targets,
    plan_transforms,
)
from runtime.guest_agent import AgentNotReady, GuestAgentError, GuestExecutor
from runtime.ssh_adapter import SshAdapter, TransformFailed

CONFIG_ROOT = Path(__file__).resolve().parents[1] / "config"

# Step kinds the engine can carry out today. D5 adds add_host, D6 adds noise. A
# level whose plan needs anything else is refused up front.
EXECUTABLE_KINDS = frozenset({"ensure_service", "firewall"})

_OP_KIND = {"add_hosts": "add_host", "noise": "noise"}

# session_events.event_type values the engine writes (migration 014). They can
# contain the answer (a moved port, a banner), so the completion report shows
# them to staff only.
ENGINE_EVENT_TYPES = frozenset({
    "guest_ready", "guest_not_ready", "transform_applied",
    "transform_failed", "framing_applied",
})


class EngineError(RuntimeError):
    """A level cannot be built, or a step failed. `problems` lists every reason."""

    def __init__(self, message: str, problems: list[str] | None = None):
        super().__init__(message)
        self.problems = problems or [message]


@dataclass(frozen=True)
class HostInfo:
    vmid: int
    ip: str | None


@dataclass(frozen=True)
class Prepared:
    plan: Plan
    descriptor_hash: str


def _prepare(snapshot: dict, config_root: Path, manifests: dict | None) -> Prepared:
    key = snapshot["experience_key"]
    try:
        profile, _scales = load_descriptors(key, config_root=config_root)
        targets, profiles = load_targets(profile, config_root)
    except (DescriptorError, ValueError) as e:
        raise EngineError(f"cannot load the profile '{key}': {e}") from e
    available = manifests if manifests is not None else load_manifests(config_root)

    problems: list[str] = []
    plan = None
    try:
        plan = plan_transforms(snapshot["transforms"], targets=targets, manifests=available, profiles=profiles)
    except PlanError as e:
        problems.extend(e.problems)

    # What the transforms ask for, whether or not the plan could be built.
    needed = {_OP_KIND.get(t["op"], "ensure_service" if t["op"] != "firewall" else "firewall")
              for t in snapshot["transforms"]}
    for kind in sorted(needed - set(EXECUTABLE_KINDS)):
        problems.append(f"the '{kind}' step is not implemented yet")

    if problems:
        raise EngineError("this level cannot be built: " + "; ".join(problems), problems)
    return Prepared(plan=plan, descriptor_hash=snapshot["descriptor_hash"])


def check_feasible(snapshot: dict, *, config_root: Path = CONFIG_ROOT, manifests: dict | None = None) -> list[str]:
    """Why this level cannot be built right now; empty if it can. No VMs touched."""
    try:
        _prepare(snapshot, config_root, manifests)
    except EngineError as e:
        return e.problems
    return []


class TransformEngine:
    def __init__(
        self,
        *,
        executor_factory: Callable[[Any, str], Any] | None = None,
        adapter_factory: Callable[[Any], Any] | None = None,
        config_root: Path = CONFIG_ROOT,
        manifests: dict[str, TemplateManifest] | None = None,
        agent_timeout_s: float = 240,
        settle_timeout_s: float = 240,
    ):
        self.executor_factory = executor_factory or (
            lambda client, node: GuestExecutor(client, node_hostname=node)
        )
        self.adapter_factory = adapter_factory or (lambda executor: SshAdapter(executor))
        self.config_root = Path(config_root)
        self._manifests = manifests
        self.agent_timeout_s = agent_timeout_s
        self.settle_timeout_s = settle_timeout_s

    def prepare(self, snapshot: dict) -> Prepared:
        """Plan and check against the templates. Raises EngineError with every
        problem, before any VM exists."""
        return _prepare(snapshot, self.config_root, self._manifests)

    def apply(
        self,
        prepared: Prepared,
        *,
        client: Any,
        node_hostname: str,
        hosts: dict[str, HostInfo],
        record: Callable[[str, dict], None],
    ) -> dict:
        """Carry out the plan against the started VMs. Returns the deployed facts."""
        steps = prepared.plan.steps
        needed: list[str] = []
        for step in steps:
            for host in ([step.target] if step.kind == "ensure_service" else step.params.get("targets", [])):
                if host and host not in needed:
                    needed.append(host)
        missing = [h for h in needed if h not in hosts]
        if missing:
            raise EngineError(f"no VM was provisioned for {missing}; cannot apply the plan")

        deployed: dict[str, dict] = {}
        firewall_facts: dict | None = None
        if needed:
            executor = self.executor_factory(client, node_hostname)
            adapter = self.adapter_factory(executor)
            self._gate(executor, needed, hosts, record)

            for step in steps:
                started = time.monotonic()
                try:
                    if step.kind == "ensure_service":
                        host = hosts[step.target]
                        f = adapter.ensure_service(host.vmid, port=step.params["port"], banner=step.params["banner"])
                        deployed[step.target] = {
                            "vmid": host.vmid, "ip": host.ip, "port": f.port,
                            "banner": f.banner, "listening": sorted(f.listening),
                        }
                        result = {"port": f.port, "listening": sorted(f.listening)}
                    elif step.kind == "firewall":
                        result = {}
                        for target in step.params["targets"]:
                            fw = adapter.apply_firewall(
                                hosts[target].vmid, step.params["rules"],
                                service_ports=[deployed[target]["port"]],
                            )
                            result = {"rules": fw.rules, "drop_rules": fw.drop_rules}
                        firewall_facts = result
                    else:  # unreachable after prepare(); a guard, not a feature
                        raise EngineError(f"the '{step.kind}' step is not implemented yet")
                except (TransformFailed, GuestAgentError) as e:
                    record("transform_failed", {"kind": step.kind, "target": step.target, "detail": str(e)})
                    raise EngineError(f"{step.kind} on {step.target or 'targets'}: {e}") from e
                record("transform_applied", {
                    "kind": step.kind, "target": step.target,
                    "params": {k: v for k, v in step.params.items() if k != "rules"},
                    "result": result, "duration_s": round(time.monotonic() - started, 2),
                })

        facts = {"descriptor_hash": prepared.descriptor_hash, "hosts": deployed, "firewall": firewall_facts}
        record("framing_applied", facts)
        return facts

    # -- readiness ------------------------------------------------------------

    def _gate(self, executor: Any, needed: list[str], hosts: dict[str, HostInfo], record) -> None:
        """The agent must answer, and boot must settle, before any step. A
        cloud-init error is reported, not fatal (the postconditions decide)."""
        for host_id in needed:
            vmid = hosts[host_id].vmid
            started = time.monotonic()
            try:
                executor.wait_for_agent(vmid, timeout_s=self.agent_timeout_s)
            except AgentNotReady as e:
                record("guest_not_ready", {"host": host_id, "vmid": vmid, "detail": str(e)})
                raise EngineError(f"{host_id}: {e}") from e
            agent_wait = round(time.monotonic() - started, 1)
            settle = executor.wait_until_settled(vmid, timeout_s=self.settle_timeout_s)
            record("guest_ready", {
                "host": host_id, "vmid": vmid, "agent_wait_s": agent_wait,
                "settle_state": settle.state, "settle_detail": settle.detail[:200],
            })
