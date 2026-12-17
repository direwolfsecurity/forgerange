# app/services/checker_feed.py
#
# Talks to the range service checker (range repo, assets/white/checker):
# the four-level checks (ping, handshake, health, integrity) in scoring rounds.
#
# What ForgeRange sends: one path's services per team (the same list as
# GET /api/paths/{id}/services: a team passes a step, that step's services
# join), plus each team's marker (team_markers) as a team value, so the
# integrity checks know what to look for. The checker takes it as is.
#
# The browser never talks to the checker: ForgeRange does, with its token
# (FORGERANGE_CHECKER_URL / _TOKEN, scope "control").

from __future__ import annotations

from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.self_register import TeamMarker


class CheckerError(Exception):
    """Something the admin should read, in plain words. status: HTTP code to answer with."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status
        self.wait = 0         # seconds, for a "checked less than a minute ago" (429)


def configured() -> bool:
    return bool(settings.CHECKER_URL and settings.CHECKER_TOKEN)


def _verify():
    return settings.CHECKER_CA or True


def explain(reply: httpx.Response) -> str:
    """A plain sentence for an answer that is not OK."""
    if reply.status_code == 401:
        return "The checker refused the token (FORGERANGE_CHECKER_TOKEN)"
    if reply.status_code == 403:
        return ("The token's scope is too small: on the checker run sudo checker token add forgerange control, "
                "and put the new token in ForgeRange's .env")
    if reply.status_code == 404:
        return "The checker is too old for this: git pull and run its install.sh --go"
    try:
        detail = reply.json().get("error")
    except ValueError:
        detail = None
    return detail or f"The checker answered {reply.status_code}"


def call(method: str, path: str, body: Optional[dict] = None, timeout: float = 15) -> dict | list:
    """One call to the checker. Raises CheckerError with a plain sentence."""
    if not configured():
        raise CheckerError("No service checker is set. Put FORGERANGE_CHECKER_URL and FORGERANGE_CHECKER_TOKEN "
                           "(scope control) in ForgeRange's .env and restart it.", status=409)
    url = settings.CHECKER_URL.rstrip("/") + path
    try:
        reply = httpx.request(method, url, json=body, timeout=timeout, verify=_verify(),
                              headers={"Authorization": "Bearer " + settings.CHECKER_TOKEN})
    except httpx.HTTPError as err:
        raise CheckerError(f"The checker is not answering ({type(err).__name__})")
    if reply.status_code == 400:
        raise CheckerError(explain(reply), status=422)
    if reply.status_code == 429:
        err = CheckerError(explain(reply), status=429)
        try:
            err.wait = int(reply.json().get("wait") or 60)
        except (ValueError, TypeError):
            err.wait = 60
        raise err
    if reply.status_code != 200:
        raise CheckerError(explain(reply))
    try:
        return reply.json()
    except ValueError:
        raise CheckerError("The checker sent something that is not JSON")


def with_markers(db: Session, services: dict) -> dict:
    """Add each team's marker as a team value: {"vars": {"marker": "dw-..."}}.
    A team with no marker yet gets none; the checker then shows its
    integrity level as missing {marker}."""
    team_ids = [t["team_id"] for t in services["teams"]]
    markers = {}
    if team_ids:
        for row in db.query(TeamMarker).filter(TeamMarker.team_id.in_(team_ids)).all():
            markers[str(row.team_id)] = row.marker
    for team in services["teams"]:
        marker = markers.get(str(team["team_id"]))
        team["vars"] = {"marker": marker} if marker else {}
    return services


def overview() -> dict:
    """Status, clock and the latest board in one answer. Never raises: a
    checker that is down shows as such, it doesn't break the page."""
    out: dict = {"configured": configured(), "error": None, "status": None, "info": None, "board": None}
    if not out["configured"]:
        return out
    try:
        out["status"] = call("GET", "/v1/status")
        out["info"] = call("GET", "/v1/info")
        if out["info"]["clock"]["round"]:
            out["board"] = call("GET", "/v1/board")
    except CheckerError as err:
        out["error"] = str(err)
    return out
