# app/services/blue_questions.py
#
# Questions blue teams answer about their own network and its documentation
# (Tim 2026-12-30). They are event objectives of kind 'blue'.
#
#   - Open from set-up until the event ends, so blue can learn before red starts.
#   - Every team earns the full points. Nobody loses any.
#   - TRIES wrong answers per team and question. The same wrong answer again
#     costs nothing, and corrected right answers give every team its tries back.
#   - The right answer can differ per team. Some come from the inventory.

from __future__ import annotations

import ipaddress
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.event_team import EventTeam
from app.models.objective import EventObjective, EventSubmission
from app.models.range_asset import RangeAsset
from app.models.self_register import AssetService
from app.models.team_asset import TeamAsset
from app.services import objectives
from app.services.practice.scoring import normalize_answer

KIND = "blue"
TRIES = 3
OPEN_IN = ("setup", "running")


class NoTriesLeft(Exception):
    """This team has used all its tries at this question."""


def blue_teams(db: Session, event_id) -> set:
    return {t for (t,) in db.query(EventTeam.team_id).filter(EventTeam.event_id == event_id,
                                                             EventTeam.side == "blue")}


def answers_for(question: EventObjective, team_id) -> list[str]:
    """The right answers for this team; empty = the question isn't for it."""
    return (question.team_answers or {}).get(str(team_id)) or list(question.answers or [])


def _wrong(db: Session, question: EventObjective, team_id) -> set[str]:
    """The different wrong answers this team has given since the right ones last changed."""
    rows = db.query(EventSubmission.typed).filter(
        EventSubmission.objective_id == question.id, EventSubmission.team_id == team_id,
        EventSubmission.outcome == "wrong")
    if question.answers_at is not None:
        rows = rows.filter(EventSubmission.at >= question.answers_at)
    return {normalize_answer(typed) for (typed,) in rows}


def tries_left(db: Session, question: EventObjective, team_id) -> int:
    return max(TRIES - len(_wrong(db, question, team_id)), 0)


def answered(db: Session, question_id, team_id) -> Optional[EventSubmission]:
    return db.query(EventSubmission).filter(
        EventSubmission.objective_id == question_id, EventSubmission.team_id == team_id,
        EventSubmission.outcome == "captured").first()


def submit(db: Session, defense, question: EventObjective, *, team, user, typed: str,
           address: str = "") -> EventSubmission:
    """Check, score and log one answer. The caller has checked that this blue team
    may answer now, and commits. Raises TooFast or NoTriesLeft (nothing is kept then)."""
    objectives.take_turn(db, defense, user)
    typed = typed.strip()[:objectives.TYPED_MAX]
    row = EventSubmission(
        event_id=defense.event_id, at=datetime.now(timezone.utc), team_id=team.id, team_name=team.name,
        user_id=user.id, username=user.username, address=address[:64], typed=typed, outcome="wrong",
        points=Decimal("0"), objective_id=question.id)
    if answered(db, question.id, team.id) is not None:
        row.outcome = "again"
    elif tries_left(db, question, team.id) == 0:
        raise NoTriesLeft()
    elif normalize_answer(typed) in {normalize_answer(a) for a in answers_for(question, team.id)}:
        row.outcome, row.points = "captured", question.points
    db.add(row)
    db.flush()
    return row


def earned(db: Session, event_id) -> dict:
    """team id -> points from these questions."""
    rows = (db.query(EventSubmission.team_id, func.sum(EventSubmission.points))
            .join(EventObjective, EventObjective.id == EventSubmission.objective_id)
            .filter(EventSubmission.event_id == event_id, EventObjective.kind == KIND)
            .group_by(EventSubmission.team_id))
    return dict(rows.all())


# ------------------------------------------------------------ answers from the inventory

SERVICES = {
    "dns": "What is the IP address of your DNS server?",
    "website": "What is the IP address of your web server?",
    "mail": "What is the IP address of your mail server?",
    "directory": "What is the IP address of your directory server?",
    "vpn": "What is the IP address of your VPN server?",
}
FIREWALL = "What is the management address of your firewall?"
HYPERVISOR = "What is the management address of your Proxmox server?"
NETWORK = "Which range network belongs to your team? Write it like 192.168.1.0/24."


def _ip(value) -> str:
    return str(value or "").split("/")[0]


def suggestions(db: Session, team_ids: set) -> list[tuple[str, dict]]:
    """(question, {team id: [right answers]}) for what the inventory knows about
    these teams' devices. The white cell reads them before using them."""
    found: dict[str, dict] = {q: {} for q in (FIREWALL, NETWORK, HYPERVISOR, *SERVICES.values())}

    def add(question: str, team_id, *values: str) -> None:
        mine = found[question].setdefault(str(team_id), [])
        mine.extend(v for v in dict.fromkeys(values) if v and v not in mine)

    owned = (db.query(RangeAsset, TeamAsset.team_id).join(TeamAsset, TeamAsset.asset_id == RangeAsset.id)
             .filter(TeamAsset.team_id.in_(team_ids), RangeAsset.status != "retired")
             .order_by(RangeAsset.name).all()) if team_ids else []
    boxes = {}
    for asset, team_id in owned:
        boxes[asset.id] = (asset, team_id)
        if asset.kind == "firewall":
            add(FIREWALL, team_id, _ip(asset.mgmt_address))
            if asset.seat_network:
                net = ipaddress.ip_network(str(asset.seat_network), strict=False)
                add(NETWORK, team_id, str(net), str(net.network_address), f"{net.network_address} {net.netmask}")
        elif asset.kind == "hypervisor":
            add(HYPERVISOR, team_id, _ip(asset.mgmt_address))
    if boxes:
        for service in (db.query(AssetService).filter(AssetService.asset_id.in_(boxes),
                                                      AssetService.service.in_(SERVICES))
                        .order_by(AssetService.service, AssetService.port)):
            asset, team_id = boxes[service.asset_id]
            # Its inside address and the one seen from outside the firewall are both right.
            add(SERVICES[service.service], team_id, _ip(service.address), _ip(asset.mgmt_address),
                *(_ip(a.get("address")) for a in asset.addresses or []))
    out = [(question, {t: v for t, v in teams.items() if v}) for question, teams in found.items()]
    return [(question, teams) for question, teams in out if teams]
