# app/tests/learn/test_solve_profile.py
#
# Golden cases for the Practice solve profile (app/services/practice/solve_profile.py).
#
# The two .jsonl files in fixtures/sensor/ are REAL output of the range repo's
# dw-sensor (assets/white/practice-proxmox/tests/netns-e2e.sh, 2026-12-21):
# two pretend labs with the same addresses on one box, Suricata on each lab
# card. scan-and-web = lab 1 (connects to ports 1-200 of the target, then
# loads a web page); one-web-request = lab 2 (one web page only).
#
# What these lock in (Tim 2026-12-21): profiles DESCRIBE a solve, never score
# it; the only automatic flag is a right answer with no attacker-target traffic.

import json
from pathlib import Path

import pytest

from app.services.practice.solve_profile import summarize, xapi_result

FIXTURES = Path(__file__).parent / "fixtures" / "sensor"
KALI, TARGET = "10.13.13.10", "10.13.13.50"
# Both recordings happened in the same few seconds; the labs "were ready" 60 s before.
READY = 1797863133.0
STOPPED = 1797863253.0


def load(name: str) -> list[dict]:
    with open(FIXTURES / name) as f:
        return [json.loads(line) for line in f if line.strip()]


def answers(right_at: str | None = "2059-12-21T14:26:00+00:00", tries: int = 2, hints: int = 0) -> dict:
    questions = {"q1": {"correct": right_at is not None, "tries": tries, "points": 5, "at": right_at}}
    return {"questions": questions, "hints": {f"t{i}": "x" for i in range(hints)}}


def profile_of(events, **kw):
    base = dict(attackers=[KALI], targets=[TARGET], window_start=READY, window_end=STOPPED, rules=2)
    base.update(kw)
    return summarize(events, **base)


def test_a_noisy_solve_is_described_not_judged():
    p = profile_of(load("scan-and-web.jsonl"), answers=answers())
    d = p["descriptors"]
    assert d["flow_count"] == 201                 # 200 probes + the web page
    assert d["ports_touched"] == 200
    assert d["ports_sample"][:3] == [1, 2, 3]
    assert d["flows_answered"] == 2               # only port 80 talked back: the probe of it, and the page
    assert d["alert_count"] == 2 and d["alert_signatures"] == 2
    assert "http" in d["protocols"] and "tcp" in d["protocols"]
    assert d["first_packet_s"] == pytest.approx(60.8, abs=0.2)
    assert d["duration_s"] == 120.0
    assert d["bytes_on_wire"] > 10_000
    assert d["answers_right"] == 1 and d["attempts"] == 2 and d["hints_used"] == 0
    assert p["contradiction"] is False
    assert {a["signature"] for a in p["alerts"]} == {"TEST SSH SYN", "TEST HTTP GET"}
    # Nothing in a profile is a score.
    assert not any("score" in key or "points" in key for key in d)


def test_a_quiet_solve_on_the_same_addresses_is_its_own_profile():
    """Lab 2 used the same addresses as lab 1 on the same box; the sensor kept them apart by card."""
    p = profile_of(load("one-web-request.jsonl"), answers=answers())
    d = p["descriptors"]
    assert d["flow_count"] == 1 and d["ports_touched"] == 1 and d["ports_sample"] == [80]
    assert d["alert_count"] == 1
    assert d["bytes_on_wire"] == 519 + 947
    assert d["packets"] == 12
    assert p["contradiction"] is False


def test_a_right_flag_with_no_traffic_is_a_contradiction():
    p = profile_of([], answers=answers())
    assert p["contradiction"] is True
    assert p["descriptors"]["flow_count"] == 0 and p["descriptors"]["first_packet_s"] is None


def test_no_traffic_and_no_right_answer_is_not_a_contradiction():
    p = profile_of([], answers=answers(right_at=None))
    assert p["contradiction"] is False


def test_traffic_between_other_hosts_does_not_count_as_the_attackers():
    events = [{"t": "flow", "start": READY + 5, "end": READY + 6, "src": "10.13.13.50", "dst": "10.13.13.51",
               "dport": 445, "proto": "TCP", "bytes_out": 300, "bytes_back": 200, "pkts_out": 3, "pkts_back": 2}]
    p = profile_of(events, targets=[TARGET, "10.13.13.51"], answers=answers())
    assert p["descriptors"]["flow_count"] == 0 and p["descriptors"]["other_flows"] == 1
    assert p["contradiction"] is True


def test_top_alerts_are_counted_and_ordered():
    alerts = [{"t": "alert", "ts": READY + i, "sid": 1 if i < 3 else 2, "sig": "A" if i < 3 else "B",
               "cat": "", "sev": 2} for i in range(4)]
    p = profile_of(alerts)
    assert [(a["signature"], a["count"], a["first_s"]) for a in p["alerts"]] == [("A", 3, 0.0), ("B", 1, 3.0)]
    assert p["descriptors"]["first_alert_s"] == 0.0


def test_first_right_answer_time_is_from_the_answers():
    p = profile_of([], answers=answers(right_at="2026-12-21T14:00:00+00:00"))
    # 2026-12-21 14:00:00 UTC = 1797861600; READY is later, so the time clamps at 0.
    assert p["descriptors"]["first_right_answer_s"] == 0.0


def test_xapi_result_uses_the_forgerange_profile_names():
    p = profile_of(load("one-web-request.jsonl"), answers=answers())
    ext = xapi_result(p)["extensions"]
    assert ext["https://forgerange.com/xapi/extensions/flow_count"] == 1
    assert ext["https://forgerange.com/xapi/extensions/contradiction"] is False
    assert ext["https://forgerange.com/xapi/extensions/alert_sids"] == [1000002]


def test_a_waiting_profile_says_when_it_will_be_ready():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from app.services.practice.solve_profile import READY_AFTER_S, profile_view

    end = datetime(2026, 12, 22, 19, 5, tzinfo=timezone.utc)
    p = SimpleNamespace(state="waiting", window_end=end, descriptors={}, alerts=[], capture_path=None,
                        capture_bytes=None, capture_truncated=False, computed_at=None,
                        contradiction=False, error=None)
    view = profile_view(p, for_teacher=False)
    assert view["ready_after"] == end + timedelta(seconds=READY_AFTER_S)
    assert "contradiction" not in view
    p.state = "done"
    assert profile_view(p, for_teacher=False)["ready_after"] is None


def test_time_to_first_packet_is_also_counted_from_when_kali_came_up():
    """Tim, 2026-12-23: the clock started while Kali was still booting. Kali's own
    first broadcast marks when it was up; the first packet to the target counts from there."""
    events = load("scan-and-web.jsonl")
    first_probe = min(e["start"] for e in events if e.get("t") == "flow")
    boot_chatter = {"t": "flow", "start": first_probe - 31.0, "end": first_probe - 31.0, "app": "failed",
                    "state": "new", "pkts_out": 1, "pkts_back": 0, "bytes_out": 649, "bytes_back": 0,
                    "src": KALI, "sport": 42488, "dst": "239.255.255.250", "dport": 3702, "proto": "UDP"}
    d = profile_of([boot_chatter] + events, answers=answers())["descriptors"]
    assert d["first_packet_s"] == pytest.approx(60.8, abs=0.2)      # from "ready", as before
    assert d["attacker_up_s"] == pytest.approx(29.8, abs=0.2)
    assert d["first_packet_after_up_s"] == pytest.approx(31.0, abs=0.2)
    assert d["flow_count"] == 201                                    # the broadcast is not lab traffic


def test_a_quiet_kali_has_no_up_time():
    d = profile_of([], answers=answers())["descriptors"]
    assert d["attacker_up_s"] is None and d["first_packet_after_up_s"] is None
