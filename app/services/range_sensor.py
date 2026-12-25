# app/services/range_sensor.py
#
# Talks to the range sensor (range repo, assets/white/range-sensor): Suricata
# on a SPAN copy of the core's edge uplinks. It sees everything between the
# team seats and the rest of the range (red, the checker, grey), but nothing
# inside a team, behind its firewall.
#
# For a defense event, ForgeRange copies the alerts to or from each team's
# seat network (the 192.168.1XX.0/24 of the devices given to the team on the
# Teams page) into event_sensor_alerts, so the timeline keeps working after
# the sensor throws its own copy away. The copy is lazy: whoever opens the
# timeline pulls what is new, at most once a minute.
#
# The browser never talks to the sensor: ForgeRange does, with its token
# (FORGERANGE_RANGE_SENSOR_URL / _TOKEN, scope "read"). Alerts never give or
# take points.

from __future__ import annotations

import ipaddress
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.models.defense import EventDefense, EventSensorAlert
from app.models.range_asset import RangeAsset
from app.models.team_asset import TeamAsset

PULL_EVERY = timedelta(seconds=60)      # at most one pull a minute per event
OVERLAP = timedelta(minutes=2)          # ask again for the last minutes: Suricata writes a little late
MOST_PER_CALL = 20000                   # the sensor's own limit for one answer


class SensorError(Exception):
    """Something the white cell should read, in plain words."""


def configured() -> bool:
    return bool(settings.RANGE_SENSOR_URL and settings.RANGE_SENSOR_TOKEN)


def _verify():
    return settings.RANGE_SENSOR_CA or True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def call(path: str, params: list[tuple[str, str]], timeout: float = 20) -> dict:
    """One GET to the sensor. Raises SensorError with a plain sentence."""
    if not configured():
        raise SensorError("No range sensor is set. Put FORGERANGE_RANGE_SENSOR_URL and "
                          "FORGERANGE_RANGE_SENSOR_TOKEN in ForgeRange's .env and restart it.")
    url = settings.RANGE_SENSOR_URL.rstrip("/") + path
    try:
        reply = httpx.get(url, params=params, timeout=timeout, verify=_verify(),
                          headers={"Authorization": "Bearer " + settings.RANGE_SENSOR_TOKEN})
    except httpx.HTTPError as err:
        raise SensorError(f"The range sensor is not answering ({type(err).__name__})")
    if reply.status_code == 401:
        raise SensorError("The range sensor refused the token (FORGERANGE_RANGE_SENSOR_TOKEN)")
    if reply.status_code != 200:
        raise SensorError(f"The range sensor answered {reply.status_code}")
    try:
        return reply.json()
    except ValueError:
        raise SensorError("The range sensor sent something that is not JSON")


def team_networks(db: Session, team_ids) -> dict:
    """{team_id: ["192.168.105.0/24", ...]}: the seat networks of the devices
    each team was given. A network two teams share belongs to neither (the
    same rule as dw-register)."""
    owners: dict[str, set] = {}
    rows = (
        db.query(RangeAsset.seat_network, TeamAsset.team_id)
        .join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
        .filter(RangeAsset.seat_network.isnot(None))
        .all()
    )
    for network, team_id in rows:
        try:
            net = str(ipaddress.ip_network(str(network), strict=False))
        except ValueError:
            continue
        owners.setdefault(net, set()).add(team_id)
    wanted = set(team_ids)
    out: dict = {team_id: [] for team_id in wanted}
    for net, teams in sorted(owners.items()):
        if len(teams) == 1:
            team_id = next(iter(teams))
            if team_id in wanted:
                out[team_id].append(net)
    return out


def _when(value) -> Optional[datetime]:
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _key(alert: dict) -> str:
    """An alert's own identity, so the same alert pulled twice is kept once."""
    parts = [alert.get("ts"), alert.get("sid"), alert.get("src"), alert.get("sport"),
             alert.get("dst"), alert.get("dport"), alert.get("proto")]
    return "|".join("" if p is None else str(p) for p in parts)


def _port(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def alert_row(event_id, team_id, team_name: str, alert: dict) -> Optional[dict]:
    """One sensor alert as an event_sensor_alerts row (None if it has no time)."""
    at = _when(alert.get("ts"))
    if at is None:
        return None
    return {
        "event_id": event_id, "team_id": team_id, "team_name": team_name, "at": at,
        "sid": _port(alert.get("sid")) or 0,
        "signature": str(alert.get("sig") or "")[:500],
        "category": str(alert.get("cat") or "")[:200],
        "severity": _port(alert.get("sev")) or 3,
        "src": str(alert.get("src") or ""), "sport": _port(alert.get("sport")),
        "dst": str(alert.get("dst") or ""), "dport": _port(alert.get("dport")),
        "proto": str(alert.get("proto") or ""),
        "key": _key(alert),
    }


def _store(db: Session, rows: list[dict]) -> int:
    if not rows:
        return 0
    stmt = insert(EventSensorAlert).values(rows).on_conflict_do_nothing(
        constraint="event_sensor_alerts_key")
    result = db.execute(stmt)
    return result.rowcount or 0


def due(defense: EventDefense, now: Optional[datetime] = None) -> bool:
    """Should the timeline pull now? Not before the start, not more than once
    a minute, and not again once everything up to the end is copied."""
    now = now or _now()
    if not configured() or defense.started_at is None:
        return False
    if defense.sensor_pulled_at and now - defense.sensor_pulled_at < PULL_EVERY:
        return False
    if defense.ended_at and defense.sensor_pulled_until and defense.sensor_pulled_until >= defense.ended_at:
        return False
    return True


def pull(db: Session, defense: EventDefense, teams: dict) -> int:
    """Copy the new alerts for each team ({team_id: name}) from the sensor.
    Returns how many rows were added. Never raises: a problem is kept in
    defense.sensor_error for the page to show. The caller commits."""
    now = _now()
    defense.sensor_pulled_at = now
    start = defense.started_at
    if start is None:
        return 0
    end = defense.ended_at or now
    since = start
    if defense.sensor_pulled_until:
        since = max(start, defense.sensor_pulled_until - OVERLAP)
    nets = team_networks(db, teams.keys())
    added = 0
    reached = end
    try:
        for team_id, name in teams.items():
            if not nets.get(team_id):
                continue
            params = [("since", str(since.timestamp())), ("until", str(end.timestamp()))]
            params += [("net", net) for net in nets[team_id]]
            answer = call("/v1/alerts", params)
            alerts = answer.get("alerts") or []
            rows = [r for r in (alert_row(defense.event_id, team_id, name, a) for a in alerts) if r]
            added += _store(db, rows)
            if answer.get("more") and rows:
                # Too many for one answer: next time, go on from the last one kept.
                reached = min(reached, max(r["at"] for r in rows))
    except SensorError as err:
        defense.sensor_error = str(err)
        return added
    missing = [name for team_id, name in teams.items() if not nets.get(team_id)]
    defense.sensor_error = ("No seat network for " + ", ".join(sorted(missing)) +
                            " (give the team its devices on the Teams page)") if missing else ""
    defense.sensor_pulled_until = reached
    return added
