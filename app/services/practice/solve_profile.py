# app/services/practice/solve_profile.py
#
# A Practice run's solve profile: what the lab sensor saw, turned into a few
# measured facts. Pure functions, no I/O: the worker (runtime/practice_sensor.py)
# fetches the sensor's flows and alerts and passes them in.
#
# The rule from the evidence design (docs/design/evidence_model.md, kept by
# Tim 2026-12-21): these DESCRIBE how a lab was solved. They are never points
# and never a grade. Less traffic is not "better"; it is just different.
#
# One automatic flag is raised: a contradiction. A right answer while the
# sensor saw no traffic at all between the attacker and any target means the
# flag came from somewhere else (shared, or a way around the lab). It is shown
# to the teacher as something to ask about, not as cheating.
#
# The event shapes come from range assets/white/practice-proxmox/sensor/dw-sensor:
#   {"t":"flow","start":s,"end":s,"src","sport","dst","dport","proto","app",
#    "pkts_out","pkts_back","bytes_out","bytes_back","state"}
#   {"t":"alert","ts":s,"sid","sig","cat","sev","src","dst","dport","proto"}

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable

PROFILE_VERSION = 1
TOP_ALERTS = 5


def _seconds_after(start: float, when: float | None) -> float | None:
    if when is None:
        return None
    return round(max(0.0, when - start), 1)


def _iso_to_epoch(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def _is_lab_flow(flow: dict, attackers: set[str], targets: set[str]) -> bool:
    """A flow between the attacker and a target, in either direction."""
    src, dst = flow.get("src"), flow.get("dst")
    return (src in attackers and dst in targets) or (src in targets and dst in attackers)


def _answer_facts(answers: dict, window_start: float) -> dict:
    questions = (answers or {}).get("questions") or {}
    hints = (answers or {}).get("hints") or {}
    right_times = [_iso_to_epoch(q.get("at")) for q in questions.values() if q.get("correct")]
    right_times = [t for t in right_times if t is not None]
    return {
        "answers_right": sum(1 for q in questions.values() if q.get("correct")),
        "attempts": sum(int(q.get("tries") or 0) for q in questions.values()),
        "hints_used": len(hints),
        "first_right_answer_s": _seconds_after(window_start, min(right_times)) if right_times else None,
    }


def summarize(
    events: Iterable[dict],
    *,
    attackers: Iterable[str],
    targets: Iterable[str],
    neighbors: Iterable[str] = (),
    window_start: float,
    window_end: float,
    answers: dict | None = None,
    rules: int = 0,
    copied: bool = True,
) -> dict[str, Any]:
    """The solve profile: {"descriptors": {...}, "alerts": [...], "contradiction": bool}."""
    # neighbors: the other machines of an Expert lab. Traffic to them is part of how
    # the lab was played, but it can't explain a right answer.
    attackers, targets, neighbors = set(attackers), set(targets), set(neighbors)
    flows = [e for e in events if e.get("t") == "flow"]
    alerts = [e for e in events if e.get("t") == "alert"]
    lab_flows = [f for f in flows if _is_lab_flow(f, attackers, targets | neighbors)]
    target_flows = [f for f in lab_flows if _is_lab_flow(f, attackers, targets)]
    neighbors_touched = {f["dst"] for f in lab_flows if f.get("src") in attackers and f.get("dst") in neighbors}

    bytes_total = sum(int(f.get("bytes_out") or 0) + int(f.get("bytes_back") or 0) for f in lab_flows)
    packets_total = sum(int(f.get("pkts_out") or 0) + int(f.get("pkts_back") or 0) for f in lab_flows)
    # Ports the attacker reached for on a lab machine (a scan shows up here).
    ports = sorted({int(f["dport"]) for f in lab_flows
                    if f.get("src") in attackers and f.get("dport") is not None and f.get("proto") in ("TCP", "UDP")})
    protocols = sorted({str(f.get("proto")).lower() for f in lab_flows if f.get("proto")}
                       | {str(f.get("app")).lower() for f in lab_flows if f.get("app") and f.get("app") != "failed"})
    # Flows that answered with data (a service that talked back), not just a refused probe.
    answered = sum(1 for f in lab_flows if int(f.get("bytes_back") or 0) > 0 and int(f.get("pkts_back") or 0) > 1)
    first_packet = min((f["start"] for f in lab_flows if f.get("src") in attackers), default=None)
    # When the attacker's machine first said anything at all (Kali's own broadcasts
    # once its network is up). Kali takes a minute or two to boot after the lab is
    # "ready", and that wait is not the student's: time to the first packet is also
    # counted from here.
    attacker_up = min((f["start"] for f in flows if f.get("src") in attackers), default=None)
    after_up = None
    if first_packet is not None and attacker_up is not None:
        after_up = round(max(0.0, first_packet - attacker_up), 1)

    by_sig: dict[Any, dict] = {}
    for alert in alerts:
        key = alert.get("sid")
        item = by_sig.setdefault(key, {"sid": alert.get("sid"), "signature": alert.get("sig") or "",
                                       "category": alert.get("cat") or "", "severity": alert.get("sev"),
                                       "count": 0, "first": alert.get("ts")})
        item["count"] += 1
        item["first"] = min(item["first"], alert.get("ts") or item["first"])
    top = sorted(by_sig.values(), key=lambda item: (-item["count"], item["first"] or 0))[:TOP_ALERTS]
    top_alerts = [{"sid": a["sid"], "signature": a["signature"], "category": a["category"],
                   "severity": a["severity"], "count": a["count"],
                   "first_s": _seconds_after(window_start, a["first"])} for a in top]
    first_alert = min((a.get("ts") for a in alerts if a.get("ts") is not None), default=None)

    facts = _answer_facts(answers or {}, window_start)
    descriptors = {
        "profile_version": PROFILE_VERSION,
        "duration_s": round(max(0.0, window_end - window_start), 1),
        "first_packet_s": _seconds_after(window_start, first_packet),
        "attacker_up_s": _seconds_after(window_start, attacker_up),
        "first_packet_after_up_s": after_up,
        "bytes_on_wire": bytes_total,
        "packets": packets_total,
        "flow_count": len(lab_flows),
        "flows_answered": answered,
        "ports_touched": len(ports),
        "ports_sample": ports[:20],
        "protocols": protocols,
        "other_flows": len(flows) - len(lab_flows),
        "neighbors": len(neighbors),
        "neighbors_touched": len(neighbors_touched),
        "alert_count": len(alerts),
        "alert_signatures": len(by_sig),
        "first_alert_s": _seconds_after(window_start, first_alert),
        "rules_loaded": rules,
        # False when the host was not copying lab traffic to the sensor: then the
        # sensor saw only broadcasts, and "no traffic" means "can't tell".
        "copied": copied,
        **facts,
    }
    contradiction = copied and facts["answers_right"] > 0 and len(target_flows) == 0
    return {"descriptors": descriptors, "alerts": top_alerts, "contradiction": contradiction}


def xapi_result(profile: dict) -> dict:
    """The profile as xAPI result extensions for an "observed" statement."""
    base = "https://forgerange.com/xapi/extensions/"
    d = profile.get("descriptors") or {}
    keys = ("duration_s", "first_packet_s", "attacker_up_s", "first_packet_after_up_s", "bytes_on_wire", "packets", "flow_count", "ports_touched",
            "protocols", "neighbors", "neighbors_touched", "alert_count", "alert_signatures", "first_alert_s", "attempts", "hints_used",
            "first_right_answer_s", "profile_version")
    ext = {base + key: d.get(key) for key in keys}
    ext[base + "contradiction"] = bool(profile.get("contradiction"))
    ext[base + "alert_sids"] = [a.get("sid") for a in profile.get("alerts") or []]
    return {"extensions": ext}


# -- what people see ---------------------------------------------------------------

# The worker reads the sensor 90 s after a run ends (runtime/practice_profiles.py
# SETTLE_S) and checks every few seconds, so the page can promise this much.
READY_AFTER_S = 100

STATE_WORDS = {
    "waiting": "The sensor's report on this run is on its way. It is ready about two minutes after the lab ends.",
    "no_sensor": "This practice server has no lab sensor, so there is no traffic view for this run.",
    "error": "The lab sensor could not be read for this run.",
    "done": "",
}


def profile_view(profile: Any, *, for_teacher: bool) -> dict[str, Any]:
    """A profile for the run's page. Students do not see the contradiction flag:
    it is a question for the teacher to ask, not a verdict on the student."""
    out = {
        "state": profile.state,
        "note": STATE_WORDS.get(profile.state, ""),
        "descriptors": dict(profile.descriptors or {}) if profile.state == "done" else {},
        "alerts": list(profile.alerts or []) if profile.state == "done" else [],
        "has_capture": bool(profile.capture_path),
        "capture_bytes": profile.capture_bytes if profile.capture_path else None,
        "capture_truncated": bool(profile.capture_truncated),
        "computed_at": profile.computed_at,
        "ready_after": None,
    }
    if profile.state == "waiting" and profile.window_end is not None:
        out["ready_after"] = profile.window_end + timedelta(seconds=READY_AFTER_S)
    if for_teacher:
        out["contradiction"] = bool(profile.contradiction)
        out["error"] = profile.error
    return out


def profile_line(profile: Any) -> str:
    """One short line for the teacher's log: '4.1 MB, 1,812 flows, 37 alerts'."""
    if profile.state != "done":
        return {"waiting": "sensor: waiting", "no_sensor": "", "error": "sensor: could not read"}.get(profile.state, "")
    d = profile.descriptors or {}
    size = int(d.get("bytes_on_wire") or 0)
    if size >= 1_000_000:
        size_text = f"{size / 1_000_000:.1f} MB"
    elif size >= 1000:
        size_text = f"{size / 1000:.0f} KB"
    else:
        size_text = f"{size} bytes"
    flows = int(d.get("flow_count") or 0)
    alerts = int(d.get("alert_count") or 0)
    line = f"{size_text}, {flows:,} flow{'s' if flows != 1 else ''}, {alerts:,} alert{'s' if alerts != 1 else ''}"
    if profile.contradiction:
        line += ", right answer with no traffic: ask about it"
    return line
