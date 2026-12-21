# app/services/red.py
#
# The red side of a defense event: beacons calling home, king-of-the-hill
# claims, and the white cell signing claims off. Blue still loses whatever red
# earns; the tally in defense.py credits the red team and debits the blue one.
#
# A beacon (dw-beacon on a box red has taken) calls POST /api/beacon with the
# red player's token. We record it per box, and once every scoring round we
# turn each live beacon into a counted finding: beacon_root_points if it runs
# as root, beacon_user_points if a normal user. "Once per round" is the unique
# key beacon:<agent>:<box>:<round>, so a chatty beacon never runs the score up.

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    EventBeaconPing, EventDefense, EventRedAgent, EventRedFinding, Team,
)
from app.services.self_register import NoTeamError, team_for_address

# A beacon counts for a round if it has called home within this long. The
# scoring rounds are ~15 minutes apart, so a beacon calling every minute is
# always fresh; one that stops (red lost the box) drops out next round.
BEACON_FRESH_SECONDS = 20 * 60

# Default points for a king-of-the-hill claim, before the white cell edits it.
CLAIM_POINTS = Decimal("25")


class RedError(Exception):
    """Something the caller did wrong (bad token, wrong side...)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_token() -> str:
    return "rh-" + secrets.token_hex(8)


# ------------------------------------------------------------------ agents (red tokens)

def agent_for_token(db: Session, token: str) -> Optional[EventRedAgent]:
    token = (token or "").strip()
    if not token:
        return None
    return db.query(EventRedAgent).filter(EventRedAgent.token == token).first()


def running_event(db: Session, agent: EventRedAgent) -> Optional[EventDefense]:
    """The agent's event, only while it is running (so old tokens go quiet)."""
    defense = db.get(EventDefense, agent.event_id)
    if defense is None or defense.state != "running":
        return None
    return defense


# ------------------------------------------------------------------ a beacon calling home

def ingest_beacon(db: Session, token: str, source_ip: Optional[str], host: str,
                  privilege: str, addresses: str) -> dict:
    """Record one call from dw-beacon. Returns a short dict for the reply.
    Raises RedError when the token is unknown or its event is not running."""
    agent = agent_for_token(db, token)
    if agent is None:
        raise RedError("unknown token")
    defense = running_event(db, agent)
    if defense is None:
        raise RedError("no running event for this token")

    priv = "root" if str(privilege).strip().lower() == "root" else "user"
    box_address = (source_ip or "").strip()[:64]
    host = (host or "").strip()[:120]

    # Which blue team is this box on? Best effort; the box may be off any team
    # network (then it just isn't scored, but we still record the call).
    blue_team_id = None
    try:
        blue = team_for_address(db, box_address)
        blue_team_id = blue.id
    except (NoTeamError, ValueError):
        blue_team_id = None

    row = (db.query(EventBeaconPing)
           .filter(EventBeaconPing.agent_id == agent.id, EventBeaconPing.box_address == box_address)
           .first())
    if row is None:
        row = EventBeaconPing(
            event_id=defense.event_id, agent_id=agent.id, blue_team_id=blue_team_id,
            box_host=host, box_address=box_address, privilege=priv,
            first_seen=_now(), last_seen=_now(), pings=1,
        )
        db.add(row)
    else:
        row.last_seen = _now()
        row.pings += 1
        row.privilege = priv
        row.box_host = host or row.box_host
        row.blue_team_id = blue_team_id if blue_team_id is not None else row.blue_team_id
    db.commit()
    return {"ok": True, "team": bool(blue_team_id), "privilege": priv}


def score_beacons_for_round(db: Session, defense: EventDefense, round_number: int) -> int:
    """Turn every live beacon into a counted finding for this scoring round.
    One finding per (agent, box, round); a box with no blue team is skipped.
    Does not commit. Returns how many findings were added."""
    fresh_after = _now() - timedelta(seconds=BEACON_FRESH_SECONDS)
    pings = (db.query(EventBeaconPing, EventRedAgent)
             .join(EventRedAgent, EventRedAgent.id == EventBeaconPing.agent_id)
             .filter(EventBeaconPing.event_id == defense.event_id,
                     EventBeaconPing.blue_team_id.isnot(None),
                     EventBeaconPing.last_seen >= fresh_after)
             .all())
    added = 0
    for ping, agent in pings:
        key = f"beacon:{agent.id}:{ping.box_address}:{round_number}"
        exists = (db.query(EventRedFinding.id)
                  .filter(EventRedFinding.event_id == defense.event_id, EventRedFinding.key == key)
                  .first())
        if exists:
            continue
        points = defense.beacon_root_points if ping.privilege == "root" else defense.beacon_user_points
        blue = db.get(Team, ping.blue_team_id)
        db.add(EventRedFinding(
            event_id=defense.event_id, team_id=ping.blue_team_id,
            team_name=blue.name if blue else "", happened_at=ping.last_seen,
            tactic="Persistence", technique_id="T1053", technique_name="Beacon",
            target=ping.box_host or ping.box_address, source="beacon", status="counted",
            points=points, red_team_id=agent.red_team_id, red_user_id=agent.user_id,
            round=round_number, key=key,
            note=f"{agent.handle} on {ping.box_host or ping.box_address} ({ping.privilege})",
        ))
        added += 1
    return added


# ------------------------------------------------------------------ king-of-the-hill claims

def submit_claim(db: Session, defense: EventDefense, agent: EventRedAgent,
                 blue_team_id: UUID, target: str, note: str) -> EventRedFinding:
    """A red player claims they planted their handle on a blue team's service.
    It waits (status 'pending') for the white cell to sign it off."""
    blue = db.get(Team, blue_team_id)
    if blue is None:
        raise RedError("that team is not in this event")
    key = f"claim:{agent.id}:{secrets.token_hex(6)}"
    finding = EventRedFinding(
        event_id=defense.event_id, team_id=blue_team_id, team_name=blue.name,
        happened_at=_now(), tactic="Impact", technique_id="T1565",
        technique_name="King of the hill", target=(target or "")[:200], source="claim",
        status="pending", points=CLAIM_POINTS, red_team_id=agent.red_team_id,
        red_user_id=agent.user_id, key=key, note=(note or "")[:500],
    )
    db.add(finding)
    db.commit()
    return finding


def sign_claim(db: Session, finding: EventRedFinding, approve: bool, points: Optional[Decimal]) -> EventRedFinding:
    """The white cell signs a claim off (counted) or turns it down (dismissed)."""
    finding.status = "counted" if approve else "dismissed"
    if approve and points is not None:
        finding.points = points
    db.commit()
    return finding
