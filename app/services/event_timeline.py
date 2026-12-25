# app/services/event_timeline.py
#
# One line of time per blue team in a defense event: what the service checker
# found, what red did, red's beacons, the range sensor's IDS alerts, and the
# team's own incident reports. The white cell reads it during the event; the
# team reads its own after the end, as its after-action review.
#
# Only changes are shown, so a 6-hour event stays readable: a service that
# stays up every round is one line, not 24. Alerts of the same rule between
# the same two addresses within 5 minutes are one line with a count.

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.models.defense import (
    EventBeaconPing, EventIncidentReport, EventRedAgent, EventRedFinding, EventRoundResult, EventSensorAlert,
)

ALERT_GROUP = timedelta(minutes=5)
MOST_ENTRIES = 3000


@dataclass
class Entry:
    at: datetime
    kind: str                 # service, red, beacon, alert, incident
    title: str
    detail: str = ""
    tone: str = "info"        # info, warn, bad, good
    ref_id: Optional[str] = None
    count: int = 1
    links: list[str] = field(default_factory=list)   # ref_ids of entries this one points at


def service_entries(rows: list[EventRoundResult]) -> list[Entry]:
    """Each service's changes between rounds. The first round shows only
    services that were not fully up; after that, every change of level."""
    out: list[Entry] = []
    last: dict[str, int] = {}
    for r in sorted(rows, key=lambda x: (x.round, x.service)):
        before = last.get(r.service)
        last[r.service] = r.level
        if before == r.level:
            continue
        if before is None and r.level >= r.max_level:
            continue
        level = f"{r.level}/{r.max_level}"
        if r.level >= r.max_level:
            title, tone = f"{r.service} back up ({level})", "good"
        elif before is None or r.level < before:
            title, tone = f"{r.service} down to {level}", "bad" if r.level == 0 else "warn"
        else:
            title, tone = f"{r.service} up to {level}", "warn"
        out.append(Entry(at=r.round_at, kind="service", title=title, detail=r.problem or f"Round {r.round}",
                         tone=tone))
    return out


def red_entries(rows: list[EventRedFinding]) -> list[Entry]:
    out = []
    for f in rows:
        what = f.technique_name or f.ability or f.note or "Red hit"
        title = f"{f.technique_id + ' ' if f.technique_id else ''}{what}"
        detail = " · ".join(x for x in [f"on {f.target}" if f.target else "", f.tactic, f.source] if x)
        counted = f.status == "counted"
        if counted:
            detail = (detail + " · " if detail else "") + f"-{float(f.blue_points if f.blue_points is not None else f.points):g}"
        else:
            detail = (detail + " · " if detail else "") + "not counted"
        out.append(Entry(at=f.happened_at, kind="red", title=title, detail=detail,
                         tone="bad" if counted else "info", ref_id=str(f.id)))
    return out


def beacon_entries(rows: list[tuple[EventBeaconPing, str]]) -> list[Entry]:
    out = []
    for ping, handle in rows:
        box = ping.box_host or ping.box_address or "a box"
        minutes = int((ping.last_seen - ping.first_seen).total_seconds() // 60)
        out.append(Entry(at=ping.first_seen, kind="beacon",
                         title=f"Red beacon calls home from {box} ({ping.privilege})",
                         detail=f"{handle} · {ping.pings} calls · last {ping.last_seen.isoformat()} "
                                f"({minutes} min owned)",
                         tone="bad", ref_id=str(ping.id)))
    return out


def alert_entries(rows: list[EventSensorAlert]) -> list[Entry]:
    """Alerts, grouped: the same rule between the same two addresses within
    5 minutes of the last one is the same line."""
    out: list[Entry] = []
    open_groups: dict[tuple, Entry] = {}
    last_seen: dict[tuple, datetime] = {}
    for a in sorted(rows, key=lambda x: x.at):
        group = (a.sid, a.src, a.dst)
        entry = open_groups.get(group)
        if entry is not None and a.at - last_seen[group] <= ALERT_GROUP:
            entry.count += 1
            last_seen[group] = a.at
            continue
        port = f":{a.dport}" if a.dport else ""
        entry = Entry(at=a.at, kind="alert", title=a.signature or f"Rule {a.sid}",
                      detail=f"{a.src} -> {a.dst}{port} {a.proto} · {a.category}".rstrip(" ·"),
                      tone="warn" if a.severity <= 2 else "info", ref_id=str(a.id))
        open_groups[group] = entry
        last_seen[group] = a.at
        out.append(entry)
    return out


def incident_entries(rows: list[EventIncidentReport]) -> list[Entry]:
    out = []
    for r in rows:
        links = [str(x) for x in (r.finding_id, r.alert_id) if x]
        scored = "not scored yet" if r.score is None else f"scored {float(r.score):g}"
        out.append(Entry(at=r.detected_at or r.submitted_at, kind="incident", title=f"Report: {r.title}",
                         detail=" · ".join(x for x in [r.technique_id, r.target, scored] if x),
                         tone="good" if links else "info", ref_id=str(r.id), links=links))
    return out


def build(db: Session, event_id, team_id) -> tuple[list[Entry], bool]:
    """The team's timeline, oldest first, and whether it was cut short."""
    rounds = (db.query(EventRoundResult)
              .filter(EventRoundResult.event_id == event_id, EventRoundResult.team_id == team_id).all())
    hits = (db.query(EventRedFinding)
            .filter(EventRedFinding.event_id == event_id, EventRedFinding.team_id == team_id).all())
    beacons = (db.query(EventBeaconPing, EventRedAgent.handle)
               .join(EventRedAgent, EventRedAgent.id == EventBeaconPing.agent_id)
               .filter(EventBeaconPing.event_id == event_id, EventBeaconPing.blue_team_id == team_id).all())
    alerts = (db.query(EventSensorAlert)
              .filter(EventSensorAlert.event_id == event_id, EventSensorAlert.team_id == team_id).all())
    reports = (db.query(EventIncidentReport)
               .filter(EventIncidentReport.event_id == event_id, EventIncidentReport.team_id == team_id).all())
    entries = (service_entries(rounds) + red_entries(hits) + beacon_entries(list(beacons))
               + alert_entries(alerts) + incident_entries(reports))
    entries.sort(key=lambda e: e.at)
    cut = len(entries) > MOST_ENTRIES
    return entries[-MOST_ENTRIES:], cut
