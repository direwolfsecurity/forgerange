"""Network map engine: tries, facts, checks on load, build rules, scoring. No database."""

import ipaddress

import pytest

from app.services.learn.netmap import play
from app.services.learn.netmap.build import board_problems, evaluate
from app.services.learn.netmap.check import check_map
from app.services.learn.netmap.model import Fact
from app.services.learn.netmap.readmap import make
from app.services.learn.packs import _refs

from .netmap_helpers import build_map, read_map


def checked(doc):
    return check_map(doc, "test-map", _refs)


def test_the_sample_maps_pass():
    for doc in (read_map(), build_map()):
        settings, items, errors = checked(doc)
        assert errors == []
        assert settings and items


def test_same_seed_same_map_other_seeds_differ():
    settings, _, _ = checked(read_map())
    assert make(settings, 5).facts == make(settings, 5).facts
    seen = {make(settings, seed).facts["you.ip"].value for seed in range(1, 30)}
    assert len(seen) > 10


@pytest.mark.parametrize("seed", range(1, 60))
def test_addresses_fit_and_the_facts_are_right(seed):
    settings, _, _ = checked(read_map())
    made = make(settings, seed)
    you = next(d for d in made.devices if d.you)
    net = ipaddress.IPv4Network(made.networks["inside-net"]["cidr"])
    addresses = [p.ip for d in made.devices for p in d.ports]
    assert len(addresses) == len(set(addresses))
    assert ipaddress.IPv4Address(you.ports[0].ip) in net
    assert you.ports[0].ip not in (str(net.network_address), str(net.broadcast_address))
    facts = made.facts
    assert facts["you.gateway"].value == str(net.network_address + 1)
    assert facts["you.gateway_device"] == Fact("fw", "device", facts["fw.name"].value)
    assert facts["you.mask"].value == str(net.netmask)
    assert facts["you.hosts"].value == str(net.num_addresses - 2)
    assert facts["you.dns"].value == facts["dns.ip"].value
    assert facts["fw.classroom.ip"].value == f"192.168.31.{facts['team'].value}"
    assert facts["fw.name"].value == f"FW-{facts['team'].value}"
    assert facts["web.zone"].value == "DMZ" and facts["web.zone"].choices == ("Outside", "Edge", "DMZ", "Inside")


def test_host_bits_in_a_cidr_mean_the_network_that_holds_it():
    doc = read_map(values={"c": {"min": 0, "max": 255}, "team": {"pick": [101]}, "size": {"pick": [26]}})
    doc["networks"][2]["cidr"] = "10.9.8.{c}/26"
    settings, _, errors = checked(doc)
    assert errors == []
    for seed in range(1, 20):
        net = ipaddress.IPv4Network(make(settings, seed).networks["inside-net"]["cidr"])
        assert net.prefixlen == 26 and net.network_address.packed[3] % 64 == 0


@pytest.mark.parametrize("change, message", [
    (lambda d: d["questions"][0].update(answer="you.nothing"), "answer must name a fact"),
    (lambda d: d["questions"][0].update(ask="Your gateway is {you.gateway}?"), "which is the answer"),
    (lambda d: d["questions"][0].update(ask="Is {fw.inside-net.ip} your gateway?"), "can show the answer"),
    (lambda d: d["questions"][0].update(hint="Look at {nope.ip}."), "is not a fact"),
    (lambda d: d["networks"][2].update(cidr="192.168.{team}.0/{size"), "not a network"),
    (lambda d: d["networks"][2].update(cidr="192.168.{nope}.0/24"), "is not one of the values"),
    (lambda d: d["networks"][2].update(cidr="192.168.{team}.0/30"), "no free address"),
    (lambda d: d["devices"][1].update(at=[1, 1]), "shares its cell"),
    (lambda d: d["devices"][1].update(kind="toaster"), "kind must be one of"),
    (lambda d: d["devices"][2]["ports"].append({"net": "dmz-net", "host": 5}), "two ports on network"),
    (lambda d: d["devices"][4]["ports"][0].update(host=0), "network address"),
    (lambda d: d["zones"][1].update(area=[2, 0, 2, 8]), "overlaps"),
    (lambda d: d["links"].append(["fw", "web"]), "linked twice"),
    (lambda d: d["links"].append(["fw", "ghost"]), "is not a device"),
    (lambda d: d["devices"][6].update(you=True), "only one device"),
    (lambda d: d.update(cables=[]), "unknown fields"),
    (lambda d: d["values"].update(classroom={"pick": [1]}), "more than one of"),
])
def test_read_map_errors(change, message):
    doc = read_map()
    change(doc)
    _, _, errors = checked(doc)
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("change, message", [
    (lambda d: d["goals"][0].update(rule={"teleport": ["a", "b"]}), "unknown rule"),
    (lambda d: d["goals"][0].update(rule={"linked": ["router", "ghost"]}), "is not a part"),
    (lambda d: d["goals"][1].update(rule={"in_zone": {"devices": ["web"], "zone": "moon"}}), "is not a zone"),
    (lambda d: d["solution"]["links"].remove(["firewall", "web"]), "does not meet it"),
    (lambda d: d["solution"]["at"].update(web=[1, 1]), "same spot"),
    (lambda d: d.update(checks=9), "checks must be"),
    (lambda d: d.update(goals=[{"id": "apart", "text": "Router and PC not cabled.",
                                "rule": {"any": [{"placed": ["pc1"]}, {"not_linked": ["router", "pc1"]}]}}]),
     None),
])
def test_build_map_errors(change, message):
    doc = build_map()
    change(doc)
    _, _, errors = checked(doc)
    if message is None:
        assert errors == []
    else:
        assert any(message in e for e in errors), errors


def test_an_empty_board_must_not_win():
    doc = build_map(goals=[{"id": "free", "text": "Nothing needed here.", "rule": {"any": [
        {"links": {"device": "internet", "min": 0, "max": 5}}, {"placed": ["router"]}]}}])
    _, _, errors = checked(doc)
    assert any("empty map" in e for e in errors)


def test_build_rules():
    settings, goals, _ = checked(build_map())
    good = settings["solution"]
    assert all(evaluate(settings, goals, good).values())
    shortcut = {"at": good["at"], "links": [*good["links"], ["switch-a", "web"]]}
    result = evaluate(settings, goals, shortcut)
    assert result["through-fw"] is False and result["edge"] is True
    direct = {"at": good["at"], "links": [*good["links"][:4], ["firewall", "pc1"]]}
    assert evaluate(settings, goals, direct)["pc-switch"] is False
    moved = {"at": {**good["at"], "web": [10, 6]}, "links": good["links"]}
    assert evaluate(settings, goals, moved)["web-dmz"] is False
    assert board_problems(settings, {"at": {"ghost": [1, 2]}, "links": []})
    assert board_problems(settings, {"at": {}, "links": [["router", "pc1"]]})
    assert board_problems(settings, {"at": {"router": [1, 1]}, "links": []})  # on the Internet's spot


def test_read_scoring():
    ip = Fact("192.168.5.1", "ip")
    state, right = play.submit(play.new_state(), ip, 2, "192.168.5.1", set())
    assert right and state["points"] == 2 and state["state"] == "right"
    state = play.take_hint(play.new_state())
    state, _ = play.submit(state, ip, 2, "192.168.5.1", set())
    assert state["points"] == 1
    state, right = play.submit(play.new_state(), ip, 2, "10.0.0.1", set())
    assert not right and state["state"] == "open"
    state, right = play.submit(state, ip, 2, "192.168.5.1", set())
    assert right and state["points"] == 1
    with pytest.raises(play.AnswerFormatError):
        play.submit(play.new_state(), ip, 1, "banana", set())
    # Two choices: one try, or it would be a free point.
    yes_no = Fact("Yes", "text", choices=("Yes", "No"))
    state, right = play.submit(play.new_state(), yes_no, 1, "no", set())
    assert state["state"] == "wrong"
    # Devices are answered by id; an id not on the map is the wrong shape.
    device = Fact("fw", "device", "FW-101")
    with pytest.raises(play.AnswerFormatError):
        play.submit(play.new_state(), device, 1, "toaster", {"fw", "pc1"})
    state, right = play.submit(play.new_state(), device, 1, "fw", {"fw", "pc1"})
    assert right
    cidr = Fact("192.168.5.0/24", "cidr")
    assert play.submit(play.new_state(), cidr, 1, "192.168.5.0 / 24", set())[1]
    summary = play.summary({"a": {"state": "right", "points": 1}, "b": {"state": "open", "points": 0}},
                           [{"id": "a"}, {"id": "b", "points": 3}])
    assert summary == {"total": 2, "seen": 1, "known": 1, "score": 25, "done": False}


def test_build_scoring():
    settings, goals, _ = checked(build_map())
    good = settings["solution"]
    half = {"at": good["at"], "links": [*good["links"], ["switch-a", "web"]]}
    state = play.check_build(play.new_build(), settings, goals, half)
    assert state["checks"] == 1 and not state["done"]
    assert state["goals"]["edge"]["points"] == 1 and state["goals"]["through-fw"]["met"] is False
    state = play.build_hint(state, "through-fw")
    state = play.build_hint(state, "edge")  # already met: no hint, no loss
    assert state["goals"]["edge"]["hint"] is False
    state = play.check_build(state, settings, goals, good)
    assert state["done"]
    assert state["goals"]["through-fw"]["points"] == 0.5 and state["goals"]["edge"]["points"] == 1
    assert play.build_summary(state, goals) == {"total": 4, "seen": 4, "known": 4, "score": 88, "done": True}
    with pytest.raises(ValueError):
        play.check_build(state, settings, goals, good)


def test_out_of_checks_ends_the_try():
    settings, goals, _ = checked(build_map(checks=1))
    state = play.check_build(play.new_build(), settings, goals, {"at": {}, "links": []})
    assert state["done"] and play.build_summary(state, goals)["score"] == 0


def test_the_engine_imports_nothing_from_forgerange():
    """export-kit copies the package to the learn repo, so it must stand alone."""
    from pathlib import Path
    folder = Path(__file__).resolve().parents[2] / "services" / "learn" / "netmap"
    for path in folder.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "from app" not in text and "import app" not in text, path.name


def test_dns_on_a_router_uses_its_address_on_my_network():
    """A home router answering DNS: the address on the laptop's network, not its outside one."""
    doc = read_map()
    for dev in doc["devices"]:
        if dev.get("dns"):
            dev["dns"] = "fw"
    settings, _, errors = checked(doc)
    assert errors == []
    facts = make(settings, 3).facts
    assert facts["you.dns"].value == facts["fw.inside-net.ip"].value == facts["you.gateway"].value
