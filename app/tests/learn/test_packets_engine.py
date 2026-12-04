"""Packet builder engine: checks on load, tries made from a seed, grading."""

import ast
import copy
from pathlib import Path

import pytest

from app.services.learn.packets import builder as pb
from app.services.learn.packets.fields import FIELDS, AnswerFormatError, normalize

from .helpers import handshake_builder


def no_refs(value, errors, where):
    pass


def check(doc):
    return pb.check_builder(doc, "test", no_refs)


def made(seed=1):
    settings, puzzles, errors = check(handshake_builder())
    assert errors == []
    return pb.make_try(settings, puzzles, seed)


def test_a_good_pack_loads():
    settings, puzzles, errors = check(handshake_builder())
    assert errors == []
    assert [p["id"] for p in puzzles] == ["syn-ack", "pong"]
    assert set(settings) == {"intro", "hosts", "values"}


def test_the_same_seed_makes_the_same_try_and_another_seed_does_not():
    a, b, c = made(5), made(5), made(6)
    assert a.puzzles["syn-ack"].answer.values == b.puzzles["syn-ack"].answer.values
    assert a.puzzles["syn-ack"].answer.values != c.puzzles["syn-ack"].answer.values


def test_from_and_to_fill_in_addresses_and_the_reply_swaps_them():
    syn_ack = made(3).puzzles["syn-ack"]
    syn = syn_ack.given[0].values
    reply = syn_ack.answer.values
    assert reply["eth.src"] == syn["eth.dst"] and reply["eth.dst"] == syn["eth.src"]
    assert reply["ip.src"] == syn["ip.dst"] and reply["ip.dst"] == syn["ip.src"]
    assert syn["ip.ttl"] == "128" and reply["ip.ttl"] == "64"
    assert reply["tcp.ack"] == str((int(syn["tcp.seq"]) + 1) % 2**32)
    assert reply["tcp.flags"] == "SYN, ACK" and syn["eth.type"] == "IPv4 (0x0800)"
    assert syn["ip.proto"] == "TCP (6)"


def test_internet_hosts_come_through_the_gateway():
    try_ = made(2)
    ping = try_.puzzles["pong"].given[0].values
    assert ping["eth.src"] == try_.hosts["gateway"].mac
    assert ping["ip.ttl"] == str(64 - 6)
    assert ping["ip.src"].startswith(("192.0.2.", "203.0.113."))


def test_the_tray_has_new_values_and_decoys_but_not_ones_already_in_the_syn():
    syn_ack = made(4).puzzles["syn-ack"]
    syn = syn_ack.given[0].values
    assert "64" in syn_ack.tray
    assert str(int(syn["tcp.seq"]) + 1) in syn_ack.tray  # the ack answer is new
    assert syn["tcp.seq"] in syn_ack.tray                # a decoy
    assert syn_ack.answer.values["tcp.seq"] not in syn_ack.tray  # "any": the student picks their own
    assert syn["ip.src"] not in syn_ack.tray             # drag it from the SYN instead


def test_grading_marks_each_box_and_any_takes_any_number():
    p = made(1).puzzles["syn-ack"]
    build = {k: v for k, v in p.answer.values.items() if k not in p.show}
    build["tcp.seq"] = "12345"
    assert pb.grade(p, None, build)["right"] is True
    build["tcp.ack"] = p.given[0].values["tcp.seq"]   # forgot the + 1
    build["tcp.flags"] = "ack syn"                    # any order, any case
    result = pb.grade(p, None, build)
    assert result["right"] is False
    assert [k for k, ok in result["marks"].items() if not ok] == ["tcp.ack"]


def test_an_empty_box_or_a_bad_shape_uses_no_try():
    p = made(1).puzzles["syn-ack"]
    build = {k: v for k, v in p.answer.values.items() if k not in p.show}
    with pytest.raises(AnswerFormatError):
        pb.submit(pb.new_state(), p, None, {**build, "ip.src": ""})
    with pytest.raises(AnswerFormatError):
        pb.submit(pb.new_state(), p, None, {**build, "eth.src": "banana"})


def test_points_like_pcap_full_half_none():
    p = made(1).puzzles["syn-ack"]
    right = {k: v for k, v in p.answer.values.items() if k not in p.show}
    wrong = {**right, "tcp.flags": "SYN"}
    state, _ = pb.submit(pb.new_state(), p, None, right)
    assert state["state"] == "right" and state["points"] == 2
    state, _ = pb.submit(pb.take_hint(pb.new_state()), p, None, right)
    assert state["points"] == 1
    state, _ = pb.submit(pb.new_state(), p, None, wrong)
    assert state["state"] == "open" and state["last"]["marks"]["tcp.flags"] is False
    state, _ = pb.submit(state, p, None, right)
    assert state["state"] == "right" and state["points"] == 1
    state, _ = pb.submit(pb.new_state(), p, None, wrong)
    state, _ = pb.submit(state, p, None, wrong)
    assert state["state"] == "wrong" and state["points"] == 0


def test_build_layers_checks_the_stack():
    p = made(1).puzzles["pong"]
    values = dict(p.answer.values)
    assert pb.grade(p, ["eth", "ip", "icmp"], values)["right"] is True
    wrong = pb.grade(p, ["eth", "ip", "udp"], {**values, "udp.sport": "1", "udp.dport": "2"})
    assert wrong["stack_ok"] is False and wrong["marks"]["udp.sport"] is False
    with pytest.raises(AnswerFormatError):
        pb.grade(p, None, values)
    with pytest.raises(AnswerFormatError):
        pb.grade(p, ["eth", "eth"], values)


def test_open_puzzles_show_no_answer():
    p = made(1).puzzles["pong"]
    view = pb.view(p, None)
    assert view["reveal"] is None and view["reply_layers"] is None and view["hint"] is None
    closed = pb.view(p, {**pb.new_state(), "state": "wrong", "tries": 2})
    assert closed["reveal"]["packet"]["layers"][2]["key"] == "icmp"
    assert closed["reply_layers"] == ["eth", "ip", "icmp"]


@pytest.mark.parametrize("change, message", [
    (lambda d: d["puzzles"][0]["reply"].update(layers=["eth", "tcp"]), "layers must be one of"),
    (lambda d: d["puzzles"][0]["reply"]["fields"].update({"udp.sport": "1"}), "udp.sport is not a field"),
    (lambda d: d["puzzles"][0].update(ask="Hi {nope}"), "{nope} is not one of the values"),
    (lambda d: d["puzzles"][0].update(ask="Hi {pc.shoe}"), "{pc.shoe} is not a host property"),
    (lambda d: d["puzzles"][0]["reply"]["fields"].update({"tcp.flags": "SYN, BOGUS"}), "not a TCP flag"),
    (lambda d: d["puzzles"][0]["reply"]["fields"].update({"tcp.sport": "{port+70000}"}), "does not fit tcp.sport"),
    (lambda d: d["puzzles"][1]["given"][0]["fields"].pop("icmp.id"), "icmp.id has no value"),
    (lambda d: d["puzzles"][1].update(id="syn-ack"), "used twice"),
    (lambda d: d["puzzles"][0]["reply"].update(build_layers=True), "nothing can be shown"),
    (lambda d: d["puzzles"][0]["reply"].update(show=[f for f in FIELDS if f.split(".")[0] in ("eth", "ip", "tcp")]),
     "leave at least one"),
    (lambda d: d["puzzles"][0].update(decoys=[str(n) for n in range(13)]), "up to 12"),
    (lambda d: d["hosts"]["pc"].update(os="dos"), "os must be one of"),
    (lambda d: d["puzzles"][0].update(explain="<b>bold</b>"), "HTML tag"),
])
def test_checks_on_load(change, message):
    doc = copy.deepcopy(handshake_builder())
    change(doc)
    _, _, errors = check(doc)
    assert any(message in e for e in errors), errors


def test_normalize_choices_by_label_word_or_number():
    assert normalize(FIELDS["arp.op"], "2") == "reply (2)"
    assert normalize(FIELDS["arp.op"], "Reply") == "reply (2)"
    assert normalize(FIELDS["eth.type"], "0x0806") == "ARP (0x0806)"
    assert normalize(FIELDS["icmp.type"], "echo reply") == "Echo reply (0)"
    assert normalize(FIELDS["tcp.flags"], "") == "none"
    assert normalize(FIELDS["eth.src"], "00-50-56-AB-CD-EF") == "00:50:56:ab:cd:ef"


def test_the_engine_is_standard_library_only():
    """The learn repo keeps a copy (tools/packetkit), so nothing else may be imported."""
    folder = Path(pb.__file__).parent
    for path in folder.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 0:
                assert node.module.split(".")[0] in {"__future__", "dataclasses", "ipaddress", "random", "re"}, path
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name in {"ipaddress", "random", "re"}, path
