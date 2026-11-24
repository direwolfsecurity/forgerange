# app/services/transform_plan.py
#
# D1 of the transform engine (docs/design/transform_engine.md): turn the
# transforms a session recorded into an ordered, minimal plan, and check it
# against what each template can actually do, BEFORE anything is cloned.
#
# Pure: no I/O, no Proxmox. Only load_manifests / load_targets read files. The
# executor that carries the plan out inside guests is a later piece (D2/D3).
#
# Two things this exists to do:
#   - collapse: the resolver emits cumulative transforms (port 22, then 2222,
#     then 64322). Only the final value of each thing is applied, so a service
#     is not restarted through every intermediate port.
#   - refuse early, completely: every problem is reported at once, so a template
#     that lacks the guest agent AND nftables says both, not one per attempt.

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.services.experience_profile import load_json

PHASES = ("hosts", "service", "firewall", "noise")
MAX_EXTRA_HOSTS = 8  # distractors are real VMs; protect host capacity

# What each service adapter can express (D3 implements ssh). A service type with
# no entry here cannot be transformed: refused, never silently skipped.
ADAPTER_OPS: dict[str, frozenset[str]] = {
    "ssh": frozenset({"service_port", "service_banner"}),
}

FIREWALL_TOOL = "nftables"
NOISE_TOOL = "curl"


class PlanError(ValueError):
    """The transforms cannot be carried out with the available templates."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


@dataclass(frozen=True)
class TemplateManifest:
    """What a Proxmox template can do (config/infra/templates/<name>.json)."""

    name: str
    agent: bool  # qemu-guest-agent installed
    service_type: str | None
    default_port: int | None
    baseline: str  # the service's state in the baseline image: masked | stopped | running
    tools: frozenset


@dataclass(frozen=True)
class TargetSpec:
    id: str  # as named in the experience profile, e.g. "target-01"
    profile: str  # target profile name, e.g. "ssh_2222"
    template: str  # Proxmox template it clones


@dataclass(frozen=True)
class Step:
    phase: str
    kind: str  # add_host | ensure_service | firewall | noise
    target: str | None
    params: dict


@dataclass(frozen=True)
class Plan:
    steps: tuple[Step, ...]
    extra_hosts: int


# ---------------------------------------------------------------------------
# Loading (the only I/O)
# ---------------------------------------------------------------------------

def load_manifests(config_root: Path) -> dict[str, TemplateManifest]:
    out: dict[str, TemplateManifest] = {}
    for path in sorted((Path(config_root) / "infra" / "templates").glob("*.json")):
        d = load_json(path)
        if d.get("object_type") != "template_manifest" or not d.get("template_name"):
            raise ValueError(f"{path.name}: not a template_manifest")
        svc = d.get("service") or {}
        out[d["template_name"]] = TemplateManifest(
            name=d["template_name"],
            agent=bool(d.get("agent", False)),
            service_type=svc.get("type"),
            default_port=svc.get("default_port"),
            baseline=svc.get("baseline", "running"),
            tools=frozenset(d.get("tools", [])),
        )
    return out


def load_targets(profile: dict, config_root: Path) -> tuple[dict[str, TargetSpec], dict[str, str]]:
    """(the experience's base targets by id, every target-profile name -> template)."""
    root = Path(config_root) / "infra" / "targets"
    by_profile = {p.stem: load_json(p)["template_name"] for p in sorted(root.glob("*.json"))}
    targets: dict[str, TargetSpec] = {}
    for t in profile["base"]["targets"]:
        if t["profile"] not in by_profile:
            raise ValueError(f"target profile '{t['profile']}' has no file in config/infra/targets/")
        targets[t["id"]] = TargetSpec(id=t["id"], profile=t["profile"], template=by_profile[t["profile"]])
    return targets, by_profile


# ---------------------------------------------------------------------------
# Planning (pure)
# ---------------------------------------------------------------------------

def plan_transforms(
    transforms: list[dict],
    *,
    targets: dict[str, TargetSpec],
    manifests: dict[str, TemplateManifest],
    profiles: dict[str, str],
) -> Plan:
    problems: list[str] = []

    def problem(msg: str) -> None:
        if msg not in problems:
            problems.append(msg)

    # 1. Final value of each thing: later transforms replace earlier ones.
    ports: dict[str, int] = {}
    banners: dict[str, str] = {}
    rules: list[dict] | None = None
    noise: dict[str, int] = {}
    distractor_profiles: list[str] = []
    for t in transforms:
        op = t["op"]
        if op in ("service_port", "service_banner"):
            if t["target"] not in targets:
                problem(f"transform '{op}' names unknown target '{t['target']}'")
            elif op == "service_port":
                ports[t["target"]] = t["port"]
            else:
                banners[t["target"]] = t["banner"]
        elif op == "firewall":
            rules = t["rules"]
        elif op == "add_hosts":
            distractor_profiles.extend([t["profile"]] * t["count"])
        elif op == "noise":
            noise[t["kind"]] = t["rate"]
        else:
            problem(f"unknown transform op '{op}'")

    if len(distractor_profiles) > MAX_EXTRA_HOSTS:
        problem(
            f"{len(distractor_profiles)} extra hosts requested; at most "
            f"{MAX_EXTRA_HOSTS} are allowed (each is a real VM)"
        )
        distractor_profiles = distractor_profiles[:MAX_EXTRA_HOSTS]

    # 2. The steps, in phase order.
    steps: list[Step] = []
    distractors: list[tuple[str, str | None]] = []  # (id, template)
    for i, prof in enumerate(distractor_profiles, start=1):
        did = f"distractor-{i:02d}"
        template = profiles.get(prof)
        if template is None:
            problem(f"add_hosts profile '{prof}' is not a known target profile")
        distractors.append((did, template))
        steps.append(Step("hosts", "add_host", did, {"profile": prof, "template": template}))

    services: list[tuple[str, str | None, int | None, str | None]] = []
    for tid, spec in targets.items():
        services.append((tid, spec.template, ports.get(tid), banners.get(tid)))
    for did, template in distractors:
        services.append((did, template, None, None))

    for hid, template, port, banner in services:
        manifest = manifests.get(template) if template else None
        final_port = port if port is not None else (manifest.default_port if manifest else None)
        steps.append(Step("service", "ensure_service", hid, {"port": final_port, "banner": banner}))

    if rules is not None:
        steps.append(Step("firewall", "firewall", None, {"rules": rules, "targets": list(targets)}))

    runner = distractors[0][0] if distractors else next(iter(targets))
    for kind, rate in noise.items():
        steps.append(Step("noise", "noise", None, {"kind": kind, "rate": rate, "runner": runner}))

    # 3. What each template can do.
    template_of = {tid: s.template for tid, s in targets.items()}
    template_of.update({did: tpl for did, tpl in distractors})

    def manifest_for(host: str) -> TemplateManifest | None:
        tpl = template_of.get(host)
        if tpl is None:
            return None  # already reported (unknown profile)
        m = manifests.get(tpl)
        if m is None:
            problem(f"template '{tpl}' has no manifest (config/infra/templates/{tpl}.json); "
                    "its capabilities are unknown")
        return m

    for step in steps:
        if step.kind == "ensure_service":
            m = manifest_for(step.target)
            if m is None:
                continue
            if not m.agent:
                problem(f"template '{m.name}' has no guest agent, which in-guest steps need")
            if m.service_type not in ADAPTER_OPS:
                problem(f"template '{m.name}' serves '{m.service_type}', which has no adapter yet")
            if step.params["port"] is None:
                problem(f"template '{m.name}' declares no default port for its service")
        elif step.kind == "firewall":
            for host in step.params["targets"]:
                m = manifest_for(host)
                if m is not None and FIREWALL_TOOL not in m.tools:
                    problem(f"template '{m.name}' lacks {FIREWALL_TOOL}, which the firewall transform needs")
        elif step.kind == "noise":
            m = manifest_for(step.params["runner"])
            if m is not None and NOISE_TOOL not in m.tools:
                problem(f"template '{m.name}' lacks {NOISE_TOOL}, which the noise transform needs")

    if problems:
        raise PlanError(problems)
    return Plan(steps=tuple(steps), extra_hosts=len(distractors))
