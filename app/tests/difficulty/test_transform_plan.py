# D1: the pure transform planner. Turns the transforms a session recorded into an
# ordered, minimal plan, and checks it against what each template can do, before
# any VM is cloned. No I/O in the planner; only the small loaders read files.

import copy
from pathlib import Path

import pytest

from app.services.experience_profile import LEVELS, load_json, resolve
from app.services.session_framing import load_descriptors
from app.services.transform_plan import (
    PlanError,
    TargetSpec,
    TemplateManifest,
    load_manifests,
    load_targets,
    plan_transforms,
)

ROOT = Path(__file__).resolve().parents[3]
KEY = "network_service_identification"

# A template that can do everything the planner may ask of it.
CAPABLE = TemplateManifest(
    name="ubuntu-ssh", agent=True, service_type="ssh", default_port=22,
    baseline="masked", tools=frozenset({"nftables", "curl"}),
)
TARGETS = {"target-01": TargetSpec(id="target-01", profile="ssh_2222", template="ubuntu-ssh")}
PROFILES = {"ssh_2222": "ubuntu-ssh"}  # target-profile name -> template (for add_hosts)


def _plan(transforms, manifests=None, targets=None, profiles=None):
    return plan_transforms(
        transforms,
        targets=targets or TARGETS,
        manifests={"ubuntu-ssh": CAPABLE} if manifests is None else manifests,
        profiles=PROFILES if profiles is None else profiles,
    )


def _level(level):
    profile, scales = load_descriptors(KEY)
    return resolve(profile, scales, perspective="offensive", level=level)["transforms"]


def _kinds(plan):
    return [(s.phase, s.kind, s.target) for s in plan.steps]


# --- collapsing: only the final value of each thing is applied ------------------------------

def test_novice_is_just_the_service_on_its_default_port():
    plan = _plan(_level("novice"))
    assert _kinds(plan) == [("service", "ensure_service", "target-01")]
    assert plan.steps[0].params == {"port": 22, "banner": None}
    assert plan.extra_hosts == 0


def test_a_moved_port_is_applied_once_not_stepped_through_each_value():
    plan = _plan(_level("expert"))
    services = [s for s in plan.steps if s.kind == "ensure_service" and s.target == "target-01"]
    assert len(services) == 1  # 22 -> 2222 -> 64322 collapses to 64322
    assert services[0].params["port"] == 64322
    assert services[0].params["banner"].startswith("Authorized users only")


def test_only_the_last_firewall_is_kept():
    fw = [s for s in _plan(_level("expert")).steps if s.kind == "firewall"]
    assert len(fw) == 1
    assert {"action": "drop", "proto": "tcp", "except_ports": [64322]} in fw[0].params["rules"]


def test_add_hosts_ops_are_summed_into_numbered_distractors():
    t = [
        {"op": "add_hosts", "count": 2, "profile": "ssh_2222", "role": "distractor"},
        {"op": "add_hosts", "count": 1, "profile": "ssh_2222", "role": "distractor"},
    ]
    plan = _plan(t)
    ids = [s.target for s in plan.steps if s.kind == "add_host"]
    assert ids == ["distractor-01", "distractor-02", "distractor-03"]
    assert plan.extra_hosts == 3


def test_distractors_listen_on_the_templates_default_port():
    plan = _plan(_level("competent"))
    ports = {s.params["port"] for s in plan.steps
             if s.kind == "ensure_service" and s.target.startswith("distractor-")}
    assert ports == {22}  # the real target is elsewhere; the distractors look ordinary


# --- order: hosts, then services, then the firewall, then noise --------------------------------

def test_phases_run_in_a_fixed_order():
    phases = [s.phase for s in _plan(_level("expert")).steps]
    assert phases == sorted(phases, key=["hosts", "service", "firewall", "noise"].index)
    assert phases[0] == "hosts" and phases[-1] == "noise"


def test_every_service_step_follows_the_hosts_it_depends_on():
    kinds = _kinds(_plan(_level("competent")))
    first_service = next(i for i, k in enumerate(kinds) if k[1] == "ensure_service")
    last_host = max(i for i, k in enumerate(kinds) if k[1] == "add_host")
    assert last_host < first_service


def test_noise_runs_from_a_distractor_when_there_is_one_else_the_target():
    with_hosts = [s for s in _plan(_level("expert")).steps if s.kind == "noise"]
    assert with_hosts[0].params["runner"] == "distractor-01"
    only_target = _plan([{"op": "noise", "kind": "background_traffic", "rate": 5}])
    assert [s.params["runner"] for s in only_target.steps if s.kind == "noise"] == ["target-01"]


def test_the_plan_is_deterministic_and_does_not_mutate_its_input():
    t = _level("expert")
    before = copy.deepcopy(t)
    assert _plan(t) == _plan(t)
    assert t == before


# --- what a template can do ---------------------------------------------------------------------------------

def _no_tools(**kw):
    return TemplateManifest(**{**CAPABLE.__dict__, "tools": frozenset(), **kw})


def test_a_firewall_needs_nftables_in_the_template():
    with pytest.raises(PlanError) as e:
        _plan(_level("proficient"), manifests={"ubuntu-ssh": _no_tools()})
    assert any("ubuntu-ssh" in p and "nftables" in p for p in e.value.problems)


def test_noise_needs_a_traffic_tool_in_the_template():
    only_nft = _no_tools(tools=frozenset({"nftables"}))
    with pytest.raises(PlanError) as e:
        _plan(_level("expert"), manifests={"ubuntu-ssh": only_nft})
    assert any("curl" in p for p in e.value.problems)


def test_in_guest_steps_need_the_guest_agent():
    with pytest.raises(PlanError) as e:
        _plan(_level("novice"), manifests={"ubuntu-ssh": _no_tools(agent=False)})
    assert any("guest agent" in p for p in e.value.problems)


def test_a_service_type_with_no_adapter_is_refused_not_skipped():
    with pytest.raises(PlanError) as e:
        _plan(_level("novice"), manifests={"ubuntu-ssh": _no_tools(service_type="modbus")})
    assert any("modbus" in p for p in e.value.problems)


def test_a_template_with_no_manifest_is_refused():
    with pytest.raises(PlanError) as e:
        _plan(_level("novice"), manifests={})
    assert any("manifest" in p and "ubuntu-ssh" in p for p in e.value.problems)


def test_an_unknown_distractor_profile_is_refused():
    t = [{"op": "add_hosts", "count": 1, "profile": "nope", "role": "distractor"}]
    with pytest.raises(PlanError) as e:
        _plan(t)
    assert any("nope" in p for p in e.value.problems)


def test_too_many_distractors_are_refused_to_protect_capacity():
    t = [{"op": "add_hosts", "count": 9, "profile": "ssh_2222", "role": "distractor"}]
    with pytest.raises(PlanError, match="at most"):
        _plan(t)


def test_every_problem_is_reported_at_once_not_just_the_first():
    with pytest.raises(PlanError) as e:
        _plan(_level("expert"), manifests={"ubuntu-ssh": _no_tools(agent=False)})
    problems = " | ".join(e.value.problems)
    assert "guest agent" in problems and "nftables" in problems and "curl" in problems


# --- the shipped files -------------------------------------------------------------------------------------------

def test_the_shipped_manifest_and_targets_load():
    manifests = load_manifests(ROOT / "config")
    assert manifests["ubuntu-ssh"].agent is True
    assert manifests["ubuntu-ssh"].service_type == "ssh"
    assert manifests["ubuntu-ssh"].baseline == "masked"
    profile, _ = load_descriptors(KEY)
    targets, profiles = load_targets(profile, ROOT / "config")
    assert targets["target-01"].template == "ubuntu-ssh"
    assert profiles["ssh_2222"] == "ubuntu-ssh"


def test_with_a_capable_template_every_level_plans():
    profile, _ = load_descriptors(KEY)
    for lvl in LEVELS:
        assert _plan(_level(lvl)).steps


def test_today_the_real_template_can_serve_levels_one_to_three_only():
    """Pins the real gap: ubuntu-ssh has no nftables, so the firewall levels cannot plan."""
    manifests = load_manifests(ROOT / "config")
    profile, _ = load_descriptors(KEY)
    targets, profiles = load_targets(profile, ROOT / "config")
    ok = {}
    for lvl in LEVELS:
        try:
            plan_transforms(_level(lvl), targets=targets, manifests=manifests, profiles=profiles)
            ok[lvl] = True
        except PlanError:
            ok[lvl] = False
    assert ok == {"novice": True, "advanced_beginner": True, "competent": True,
                  "proficient": False, "expert": False}
