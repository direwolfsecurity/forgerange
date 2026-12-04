"""PCAP exercises, no database: the ARP scenario, checking an exercise,
answers and scoring."""

import ipaddress
import shutil
import subprocess

import pytest

from app.services.learn.packs import _refs
from app.services.learn.pcap import exercise as ex
from app.services.learn.pcap.arp import ARP, VENDORS
from app.services.learn.pcap.registry import SCENARIOS, generate
from app.services.learn.pcap.scenarios import ScenarioError, check_options, fact_available, manifest
from app.services.learn.pcap.pcapfile import read_pcap
from app.services.learn.pcap.trace import pcap_bytes

from .helpers import arp_exercise

ALL_ON = {"noise_pairs": 4, "unanswered": True, "gratuitous": True, "spoof": True}


def test_same_seed_same_capture_other_seed_other_capture():
    a = generate("arp", ALL_ON, 1234)
    b = generate("arp", ALL_ON, 1234)
    c = generate("arp", ALL_ON, 1235)
    assert pcap_bytes(a.frames) == pcap_bytes(b.frames)
    assert {k: v.value for k, v in a.facts.items()} == {k: v.value for k, v in b.facts.items()}
    assert a.facts["target_mac"].value != c.facts["target_mac"].value


@pytest.mark.parametrize("seed", range(40))
def test_every_located_fact_is_really_in_its_frame(seed):
    made = generate("arp", ALL_ON, seed)
    frames = read_pcap(pcap_bytes(made.frames))
    assert len(frames) == len(made.frames) == int(made.facts["frame_count"].value)
    for name, fact in made.facts.items():
        spec = ARP.fact(name)
        assert spec is not None, name
        if not spec.located:
            assert fact.frame is None
            continue
        frame = made.frames[fact.frame - 1]
        spot = frame.find(fact.field)
        raw = frame.data[spot.offset:spot.offset + spot.length]
        if spec.kind == "mac":
            assert ":".join(f"{b:02x}" for b in raw) == fact.value
        elif spec.kind == "ip":
            assert str(ipaddress.IPv4Address(raw)) == fact.value
        elif name.endswith("_frame"):
            assert int(fact.value) == fact.frame
        elif name == "target_vendor":
            assert raw[:3].hex(":") == VENDORS[fact.value]


@pytest.mark.parametrize("seed", range(40))
def test_the_main_exchange_has_one_answer(seed):
    made = generate("arp", ALL_ON, seed)
    target = made.facts["target_ip"].value
    asks = [f for f in made.frames if f.info == f"Who has {target}? Tell {made.facts['asker_ip'].value}"]
    assert len(asks) == 1
    assert not any(f.info.startswith(f"Who has {target}?") and f not in asks for f in made.frames)
    replies = [f for f in made.frames if f.info.startswith(f"{target} is at ")]
    assert len(replies) == 1 and replies[0].number == int(made.facts["reply_frame"].value)


def test_options_off_means_no_optional_facts():
    made = generate("arp", {"noise_pairs": 0}, 7)
    assert "attacker_mac" not in made.facts and "unanswered_ip" not in made.facts
    assert made.facts["frame_count"].value == "2"


def test_option_ranges_and_limits():
    assert check_options(ARP, {"noise_pairs": {"min": 1, "max": 5}}) == []
    assert check_options(ARP, {"noise_pairs": 99})
    assert check_options(ARP, {"noise_pairs": {"min": 5, "max": 1}})
    assert check_options(ARP, {"spoof": "yes"})
    assert check_options(ARP, {"nope": 1})
    counts = {generate("arp", {"noise_pairs": {"min": 0, "max": 3}}, s).options["noise_pairs"] for s in range(50)}
    assert counts == {0, 1, 2, 3}
    with pytest.raises(ScenarioError):
        generate("nope", {}, 1)


def test_manifest_lists_every_fact():
    data = manifest(SCENARIOS)
    arp = data["scenarios"][0]
    assert arp["key"] == "arp" and arp["version"] == ARP.version
    assert {f["name"] for f in arp["facts"]} == {f.name for f in ARP.facts}
    assert not fact_available(ARP.fact("attacker_mac"), {})
    assert fact_available(ARP.fact("attacker_mac"), {"spoof": True})


@pytest.mark.skipif(shutil.which("tshark") is None, reason="tshark is not installed")
def test_wireshark_reads_it_the_same_way(tmp_path):
    made = generate("arp", ALL_ON, 99)
    path = tmp_path / "arp.pcap"
    path.write_bytes(pcap_bytes(made.frames))
    for name, fact in made.facts.items():
        if fact.frame is None or ARP.fact(name).kind not in ("mac", "ip"):
            continue
        out = subprocess.run(
            ["tshark", "-r", str(path), "-Y", f"frame.number == {fact.frame}", "-T", "fields", "-e", fact.field],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        assert out == fact.value, name
    for name in ("request_count", "reply_count", "broadcast_count", "spoof_count", "unanswered_tries"):
        fact = made.facts[name]
        out = subprocess.run(["tshark", "-r", str(path), "-Y", fact.filter], capture_output=True, text=True,
                             check=True).stdout
        assert len(out.strip().splitlines()) == int(fact.value), name


# ------------------------------------------------------------ exercise.json

def check(doc):
    return ex.check_exercise(doc, "test-arp", _refs)


def test_a_good_exercise_passes():
    settings, questions, errors = check(arp_exercise())
    assert errors == []
    assert settings["scenario"] == "arp" and len(questions) == 3


@pytest.mark.parametrize("change, message", [
    ({"scenario": "dns"}, "scenario must be one of"),
    ({"options": {"noise_pairs": 50}}, "noise_pairs must be"),
    ({"questions": []}, "questions must be a list"),
    ({"surprise": 1}, "unknown fields"),
])
def test_bad_exercise_level(change, message):
    _, _, errors = check(arp_exercise(**change))
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("change, message", [
    ({"answer": "nope"}, "answer must name a fact"),
    ({"answer": "attacker_mac"}, "needs the option spoof"),
    ({"ask": "What answered {target_ip} with {target_mac}?"}, "which is the answer"),
    ({"ask": "Who has {wat}?"}, "{wat} is not a fact"),
    ({"ask": "What is { this?"}, "not a {fact_name}"),
    ({"hint": "Look for <b>this</b>"}, "HTML tag"),
    ({"points": 9}, "points must be"),
    ({"frameworks": ["attack:nope"]}, "is not a framework ID"),
    ({"ask": "What is the MAC for the asker, {asker_mac}?", "answer": "reply_eth_dst"}, "can show the answer"),
])
def test_bad_questions(change, message):
    doc = arp_exercise()
    doc["questions"][0] = {**doc["questions"][0], **change}
    _, _, errors = check(doc)
    assert any(message in e for e in errors), errors


def test_duplicate_question_ids():
    doc = arp_exercise()
    doc["questions"][1]["id"] = "who-answered"
    _, _, errors = check(doc)
    assert any("used twice" in e for e in errors)


# ------------------------------------------------------------ answers and points

@pytest.mark.parametrize("kind, typed, stored", [
    ("mac", "00-50-56-AB-CD-EF", "00:50:56:ab:cd:ef"),
    ("mac", "0050.56ab.cdef", "00:50:56:ab:cd:ef"),
    ("ip", " 10.0.0.5 ", "10.0.0.5"),
    ("number", "1,024", "1024"),
])
def test_answers_are_read_kindly(kind, typed, stored):
    spec = next(f for f in ARP.facts if f.kind == kind)
    assert ex.normalize(spec, typed) == stored


@pytest.mark.parametrize("name, typed", [
    ("target_mac", "00:50:56"), ("target_ip", "10.0.0"), ("frame_count", "twelve"),
    ("target_vendor", "Microsoft"), ("target_mac", ""),
])
def test_the_wrong_shape_is_refused(name, typed):
    with pytest.raises(ex.AnswerFormatError):
        ex.normalize(ARP.fact(name), typed)


def test_points():
    spec, made = ARP.fact("target_mac"), generate("arp", {}, 3)
    fact = made.facts["target_mac"]

    first, right = ex.submit(ex.new_state(), spec, fact, 2, fact.value.upper())
    assert right and first["state"] == "right" and first["points"] == 2

    hinted, right = ex.submit(ex.take_hint(ex.new_state()), spec, fact, 2, fact.value)
    assert right and hinted["points"] == 1

    once, right = ex.submit(ex.new_state(), spec, fact, 2, "00:00:00:00:00:01")
    assert not right and once["state"] == "open"
    second, right = ex.submit(once, spec, fact, 2, fact.value)
    assert right and second["points"] == 1

    out, _ = ex.submit(once, spec, fact, 2, "00:00:00:00:00:02")
    assert out["state"] == "wrong" and out["points"] == 0
    with pytest.raises(ValueError):
        ex.submit(out, spec, fact, 2, fact.value)

    questions = [{"id": "a", "points": 2}, {"id": "b", "points": 2}]
    assert ex.summary({"a": first, "b": out}, questions) == {
        "total": 2, "seen": 2, "known": 1, "score": 50, "done": True}
    assert ex.summary({"a": hinted}, questions)["done"] is False
