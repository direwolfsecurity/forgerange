"""PCAP recipes, no database: every block checked against Wireshark,
the checks a pack's recipe goes through, and the kit staying self-contained."""

import copy
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.learn.packs import _refs
from app.services.learn.pcap import exercise as ex
from app.services.learn.pcap.recipe import RecipeError, check_recipe, recipe_scenario
from app.services.learn.pcap.registry import generate_for, scenario_for
from app.services.learn.pcap.pcapfile import read_pcap
from app.services.learn.pcap.trace import pcap_bytes

from .helpers import every_block_traffic, http_login_exercise

PACKAGE = Path(__file__).resolve().parents[2] / "services" / "learn" / "pcap"


def build(traffic, seed):
    return generate_for(recipe_scenario(traffic), None, seed)


def run_error(traffic) -> str:
    with pytest.raises(RecipeError) as caught:
        build(traffic, 1)
    return str(caught.value)


# ------------------------------------------------------------ what a recipe makes

@pytest.mark.parametrize("seed", range(10))
def test_every_block_builds_and_its_facts_are_in_the_bytes(seed):
    made = build(every_block_traffic(), seed)
    assert len(read_pcap(pcap_bytes(made.frames))) == len(made.frames)
    assert [f.number for f in made.frames] == list(range(1, len(made.frames) + 1))
    times = [f.time_us for f in made.frames]
    assert times == sorted(times)
    for name, fact in made.facts.items():
        if fact.frame is None:
            continue
        frame = made.frames[fact.frame - 1]
        spot = next(f for f in frame.fields if f.name == fact.field)
        assert spot.offset + spot.length <= len(frame.data), name
    facts = {k: v.value for k, v in made.facts.items()}
    assert facts["user"] in made.frames[made.facts["user"].frame - 1].data.decode("latin-1")
    assert facts["syn_count"] == "7"      # login, ftp, scan x3, quiet, tls (quiet's second try is "syn-retry")
    assert facts["scan_count"] == "3"
    assert int(facts["dns_count"]) >= 2
    assert facts["sni"] == "shop.gadgets.example"


def test_same_seed_same_capture():
    a, b, c = (build(every_block_traffic(), s) for s in (7, 7, 8))
    assert pcap_bytes(a.frames) == pcap_bytes(b.frames)
    assert pcap_bytes(a.frames) != pcap_bytes(c.frames)


def test_frame_labels_name_the_steps():
    made = build(every_block_traffic(), 3)
    labels = {f.label for f in made.frames if f.label}
    for label in ("boot.discover", "boot.offer", "boot.request", "boot.ack", "gw.request", "gw.reply",
                  "lookup.query", "lookup.response", "ping.request1", "ping.reply2", "trace.probe1-1",
                  "trace.hop1-1", "login.syn", "login.syn-ack", "login.ack", "login.request", "login.response",
                  "login.fin", "login.fin-ack", "login.last-ack", "ftp.user", "ftp.pass", "scan.rst", "scan#3.rst",
                  "quiet.syn-retry", "tls.client-hello", "tls.server-hello", "tls.data1", "syslog.data1"):
        assert label in labels, label


def _tshark_fields(path: Path, number: int, names: list[str]) -> dict[str, list[str]]:
    args = ["tshark", "-r", str(path), "-Y", f"frame.number == {number}", "-T", "fields",
            "-E", "separator=/t", "-E", "aggregator=\x1f"]
    for name in names:
        args += ["-e", name]
    out = subprocess.run(args, capture_output=True, text=True, check=True).stdout.rstrip("\n").split("\t")
    return {name: value.split("\x1f") for name, value in zip(names, out)}


@pytest.mark.skipif(shutil.which("tshark") is None, reason="tshark is not installed")
@pytest.mark.parametrize("seed", (1, 2))
def test_wireshark_reads_every_field_the_same_way(tmp_path, seed):
    """Every field every block writes (name, offset, value) is what
    Wireshark says it is."""
    made = build(every_block_traffic(), seed)
    path = tmp_path / "all.pcap"
    path.write_bytes(pcap_bytes(made.frames))
    for frame in made.frames:
        names = sorted({f.name for f in frame.fields})
        seen = _tshark_fields(path, frame.number, names)
        for item in frame.fields:
            got = seen[item.name]
            if item.name == "http.file_data":  # Wireshark prints this one as hex
                assert frame.data[item.offset:item.offset + item.length].hex() in got, (frame.label, item)
            else:
                assert item.shows in got, (frame.number, frame.label, item, got)


@pytest.mark.skipif(shutil.which("tshark") is None, reason="tshark is not installed")
def test_wireshark_finds_no_problems(tmp_path):
    made = build(every_block_traffic(), 4)
    path = tmp_path / "all.pcap"
    path.write_bytes(pcap_bytes(made.frames))
    out = subprocess.run(["tshark", "-r", str(path), "-o", "ip.check_checksum:TRUE", "-o", "tcp.check_checksum:TRUE",
                          "-o", "udp.check_checksum:TRUE", "-q", "-z", "expert,warn"],
                         capture_output=True, text=True, check=True).stdout
    # The only warnings: the 3 refused ports of the scan step (RST).
    summaries = re.findall(r"^\s+(\d+)\s+(\S+)\s+(\S+)\s+(.+)$", out, re.M)
    assert [(count, text) for count, _, _, text in summaries] == [("3", "Connection reset (RST)")], out
    counted = subprocess.run(["tshark", "-r", str(path), "-Y", "tcp.flags.syn == 1 && tcp.flags.ack == 0"],
                             capture_output=True, text=True, check=True).stdout
    assert len(counted.strip().splitlines()) == int(made.facts["syn_count"].value) + 1  # + quiet.syn-retry


# ------------------------------------------------------------ checks

@pytest.mark.parametrize("change, message", [
    (lambda t: t.update(surprise=1), "unknown fields"),
    (lambda t: t["steps"].append({"do": "smtp"}), "do must be one of"),
    (lambda t: t["steps"][0].update(colour="red"), "unknown fields ['colour']"),
    (lambda t: t["steps"][1].pop("to"), "missing ['to']"),
    (lambda t: t["steps"][1].update(name="boot"), "used twice"),
    (lambda t: t["steps"][5].update(marks={"not a field": "x"}), "is not a Wireshark field name"),
    (lambda t: t["steps"][7].update(repeat=99), "repeat must be"),
    (lambda t: t["hosts"]["pc"].update(vendor="Acme"), "vendor must be one of"),
    (lambda t: t["hosts"]["pc"].update(hops=3), "only internet hosts have hops"),
    (lambda t: t["values"].update(x={"words": "nope"}), "words must be one of"),
    (lambda t: t["facts"]["user"].pop("field"), "frame needs a field"),
    (lambda t: t["facts"]["syn_count"].update(kind="ip"), "are numbers"),
    (lambda t: t.update(network="8.8.8.0/24"), "private network"),
])
def test_shape_errors(change, message):
    traffic = every_block_traffic()
    change(traffic)
    errors = check_recipe(traffic)
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize("change, message", [
    (lambda t: t["steps"][1].update(to="printer"), "names no host ('printer')"),
    (lambda t: t["steps"][2].update(query="{nope}"), "{nope} is not a value"),
    (lambda t: t["steps"][2].update(query="a { b"), "a { or }"),
    (lambda t: t["facts"]["user"].update(frame="ftp.nothing"), "no frame 'ftp.nothing'"),
    (lambda t: t["facts"]["user"].update(field="http.host"), "has no field http.host"),
    (lambda t: t["facts"]["user"].update(value="{pass}"), "is not in ftp.request.arg"),
    (lambda t: t["facts"]["web_ip"].update(kind="mac"), "kind mac"),
    (lambda t: t["steps"][6]["messages"][1].update(marks={"ftp.request.arg": "nothere"}), "not in the data"),
    (lambda t: t["steps"][1].update(to="web"), "ARP only works"),
    (lambda t: t["steps"][7].update(repeat=30, port="{n}"), None),
    (lambda t: t["steps"].append({"do": "ping", "from": "pc", "to": "srv", "count": 30, "repeat": 30})
     or t["steps"].append({"do": "ping", "from": "pc", "to": "srv", "count": 30, "repeat": 30})
     or t["steps"].append({"do": "ping", "from": "pc", "to": "srv", "count": 30, "repeat": 30}), "more than 3000"),
])
def test_run_errors(change, message):
    traffic = every_block_traffic()
    change(traffic)
    assert check_recipe(traffic) == []
    if message is None:
        build(traffic, 1)
    else:
        assert message in run_error(traffic)


def test_an_exercise_with_traffic():
    settings, questions, errors = ex.check_exercise(http_login_exercise(), "test-http", _refs)
    assert errors == []
    assert set(settings) == {"traffic", "intro"} and len(questions) == 2
    scenario = scenario_for(settings)
    assert scenario.tag == "recipe@1" and scenario.fact("password").kind == "text"
    made = generate_for(scenario, None, 12)
    assert made.facts["password"].value in made.frames[made.facts["password"].frame - 1].data.decode("latin-1")


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(scenario="arp"), "not both"),
    (lambda d: d["traffic"]["steps"][1].update(to="nobody"), "sample capture 1"),
    (lambda d: d["questions"][0].update(answer="nope"), "answer must name a fact of traffic.facts"),
    (lambda d: d["questions"][0].update(ask="Did {user} log in?"), "{user} is not a fact of traffic.facts"),
    (lambda d: d["questions"][0].update(hint="It is in frame {login_frame}, {password}"), "which is the answer"),
])
def test_bad_traffic_exercises(change, message):
    doc = http_login_exercise()
    change(doc)
    _, _, errors = ex.check_exercise(doc, "test-http", _refs)
    assert any(message in e for e in errors), errors


def test_a_recipe_never_changes_the_pack_it_came_from():
    traffic = every_block_traffic()
    before = copy.deepcopy(traffic)
    build(traffic, 5)
    assert traffic == before


def test_values_and_templates():
    traffic = {
        "values": {"a": {"pick": ["x"]}, "b": {"text": "{a}-{{literal}}"}, "c": {"base64": "{a}:{a}"},
                   "d": {"number": [5, 5]}, "e": {"hex": 4}},
        "steps": [{"do": "udp", "name": "u", "from": "gateway", "to": "gateway2", "port": "{d}",
                   "messages": [{"from": "client", "data": "{b} {c} {e} {n}"}]}],
        "hosts": {"gateway2": {}},
        "facts": {"b": {"value": "{b}"}, "data": {"value": "{c}", "frame": "u.data1", "field": "udp.length"}},
    }
    with pytest.raises(RecipeError) as caught:
        build(traffic, 1)
    assert "is not in udp.length" in str(caught.value)
    traffic["facts"].pop("data")
    made = build(traffic, 1)
    assert made.facts["b"].value == "x-{literal}"
    payload = made.frames[0].data[42:].decode()
    assert payload.startswith("x-{literal} eDp4 ") and payload.endswith(" 1")
    assert made.frames[0].find("udp.dstport").shows == "5"


# ------------------------------------------------------------ the kit

def test_the_package_stands_alone():
    """No imports from the rest of ForgeRange: the learn repo copies this
    folder (tools/pcapkit) so authors can run their recipes."""
    for path in PACKAGE.glob("*.py"):
        text = path.read_text()
        assert not re.search(r"^\s*(from|import)\s+app\b", text, re.M), path.name
        for module in re.findall(r"^(?:from|import)\s+([a-z_0-9]+)", text, re.M):
            assert module in {"__future__", "base64", "dataclasses", "ipaddress", "random", "re", "struct",
                              "typing"}, (path.name, module)


def test_random_is_only_the_seeded_one():
    for path in PACKAGE.glob("*.py"):
        text = path.read_text()
        assert "random.random(" not in text and "random.choice(" not in text, path.name
    made = generate_for(recipe_scenario(every_block_traffic()), None, 3)
    random.seed(99)
    again = generate_for(recipe_scenario(every_block_traffic()), None, 3)
    assert pcap_bytes(made.frames) == pcap_bytes(again.frames)
