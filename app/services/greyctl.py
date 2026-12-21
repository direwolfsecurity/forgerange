# app/services/greyctl.py
#
# Talks to greyctl, the range control server (range repo, assets/white/control;
# its API.md is the reference). greyctl changes what the fake internet says:
# GeoIP, whois, DNS, the registrar, the MQTT broker and the package mirror,
# and it saves and restores snapshots of all of that.
#
# ForgeRange's token has scope "exercise": it can save and restore snapshots
# (not "zero"), switch MQTT and the mirror, and re-apply. Reset to zero stays
# a teacher job on the control server (greyctl reset).
#
# The browser never talks to greyctl: ForgeRange does, with its token
# (FORGERANGE_GREYCTL_URL / _TOKEN / _CA).

from __future__ import annotations

import re
from typing import Optional

import httpx

from app.config import settings

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


class GreyError(Exception):
    """Something the admin should read, in plain words. status: HTTP code to answer with."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def configured() -> bool:
    return bool(settings.GREYCTL_URL and settings.GREYCTL_TOKEN)


def _explain(reply: httpx.Response) -> str:
    if reply.status_code == 401:
        return "greyctl refused the token (FORGERANGE_GREYCTL_TOKEN)"
    if reply.status_code == 403:
        return ("The token's scope is too small, or that needs the teacher: on the control server run "
                "sudo greyctl token add forgerange exercise")
    try:
        detail = reply.json().get("error")
    except ValueError:
        detail = None
    return detail or f"greyctl answered {reply.status_code}"


def call(method: str, path: str, body: Optional[dict] = None, timeout: float = 30) -> dict:
    """One call to greyctl. Raises GreyError with a plain sentence.

    A change waits until every grey server is done (a GeoIP rebuild takes a
    while), so changes get a long timeout."""
    if not configured():
        raise GreyError("greyctl is not set up. Put FORGERANGE_GREYCTL_URL and FORGERANGE_GREYCTL_TOKEN "
                        "(scope exercise) in ForgeRange's .env and restart it.", status=409)
    url = settings.GREYCTL_URL.rstrip("/") + path
    try:
        reply = httpx.request(method, url, json=body, timeout=timeout, verify=settings.GREYCTL_CA or True,
                              headers={"Authorization": "Bearer " + settings.GREYCTL_TOKEN})
    except httpx.HTTPError as err:
        raise GreyError(f"greyctl is not answering ({type(err).__name__}). On the control server check "
                        "systemctl status greyctl-api: is it running, and on https or plain http "
                        "(it uses plain http until it has a certificate)?")
    if reply.status_code in (400, 404, 409):
        raise GreyError(_explain(reply), status=422 if reply.status_code == 400 else reply.status_code)
    if reply.status_code != 200:
        raise GreyError(_explain(reply))
    try:
        return reply.json()
    except ValueError:
        raise GreyError("greyctl sent something that is not JSON")


CHANGE_TIMEOUT = 660   # API.md: allow up to 11 minutes


def overview() -> dict:
    """Everything the dashboard shows, in one answer. Never raises."""
    out: dict = {"configured": configured(), "url": settings.GREYCTL_URL or None,
                 "error": None, "health": None, "info": None,
                 "snapshots": [], "exercises": [], "mqtt": None, "mirror": None}
    if not out["configured"]:
        return out
    try:
        out["health"] = call("GET", "/v1/health")
        out["info"] = call("GET", "/v1/info")
        out["snapshots"] = call("GET", "/v1/snapshots").get("snapshots", [])
        out["exercises"] = call("GET", "/v1/exercises").get("exercises", [])
    except GreyError as err:
        out["error"] = str(err)
        return out
    # MQTT and the mirror are optional on the control server (409 = not set there).
    for key, path in (("mqtt", "/v1/mqtt"), ("mirror", "/v1/mirror")):
        try:
            out[key] = call("GET", path).get(key)
        except GreyError:
            out[key] = None
    return out


def event_snapshot_name(event_id) -> str:
    """The greyctl snapshot a defense event saves at Start: ev-<8 hex>-start."""
    return "ev-" + str(event_id).replace("-", "")[:8] + "-start"


def save_snapshot(name: str, note: str) -> list[str]:
    if not NAME_RE.match(name) or name == "zero":
        raise GreyError("Snapshot names are lower-case letters, digits and -, up to 32 characters (not zero)",
                        status=422)
    answer = call("POST", "/v1/snapshots", {"name": name, "note": note[:200], "replace": True},
                  timeout=CHANGE_TIMEOUT)
    return list(answer.get("report") or [f"snapshot {name} saved"])
