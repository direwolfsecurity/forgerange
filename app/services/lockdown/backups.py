# app/services/lockdown/backups.py
#
# Nightly backups of a team's Proxmox server to the range's backup server (PBS).
#
# On the backup server, each team server has a section (a PBS namespace) of its
# own under "teams", and an API token that can only back up to that section and
# restore from it. It can't delete old backups: the backup server thins those
# out itself. So nobody on one team's server can reach another team's backups,
# or erase their own.
#
# On the team's server, that is one storage and one nightly job. Students don't
# see the storage: only staff are given rights on it.
#
# prepare_backup_server runs once, with the backup server's root login, when it
# is connected. TeamBackups then uses the login made there.

from __future__ import annotations

import re
import secrets
import time
import zlib
from dataclasses import dataclass
from typing import Any, Callable, Optional

from app.services.practice.server_setup import SetupError

# On the backup server.
SECTION = "teams"
USER = "forgerange-teams@pbs"
PRUNE_JOB = "forgerange-teams"
KEEP = {"keep-daily": 7, "keep-weekly": 4, "keep-monthly": 12}

# On a team's server.
STORAGE = "range-backups"
JOB = "range-nightly"

# The backup server remembers who may do what for up to 5 seconds. Until then a
# new token can't see the datastore, and Proxmox refuses to add the storage.
RIGHTS_TRIES = 6
RIGHTS_WAIT_S = 2.0


def prepare_backup_server(api, datastore: str, *, keep_login: bool) -> tuple[Optional[str], list[str]]:
    """As root on the backup server: the section for the teams, a login that can
    manage only that section, and the clean-up of old backups. keep_login:
    ForgeRange has the login's password already. Returns the new password (None:
    kept) and a line for each thing done. Safe to run again."""
    lines: list[str] = []
    if SECTION not in _sections(api, datastore):
        api.post(f"admin/datastore/{datastore}/namespace", {"name": SECTION})
        lines.append(f"Section {SECTION} made on {datastore}, for the teams' servers")

    password: Optional[str] = None
    exists = USER in {u.get("userid") for u in api.get("access/users") or []}
    if not (exists and keep_login):
        password = secrets.token_urlsafe(32)
        if exists:
            api.put("access/password", {"userid": USER, "password": password})
        else:
            api.post("access/users", {"userid": USER, "password": password,
                                      "comment": "ForgeRange: the teams' backup sections"})
        lines.append(f"Login {USER} {'given a new password' if exists else 'made'} (ForgeRange keeps it)")
    _allow(api, f"/datastore/{datastore}/{SECTION}", "DatastoreAdmin", USER)

    if PRUNE_JOB not in {j.get("id") for j in api.get("config/prune") or []}:
        api.post("config/prune", {"id": PRUNE_JOB, "store": datastore, "ns": SECTION, "schedule": "06:00",
                                  "comment": "ForgeRange: thin out the teams' old backups", **KEEP})
        lines.append(f"Old team backups are thinned out: {KEEP['keep-daily']} daily, {KEEP['keep-weekly']} weekly "
                     f"and {KEEP['keep-monthly']} monthly ones stay")
    if not (api.get(f"config/datastore/{datastore}") or {}).get("gc-schedule"):
        # Without it, removed backups never give their space back.
        api.put(f"config/datastore/{datastore}", {"gc-schedule": "daily"})
        lines.append(f"{datastore} frees unused space every day")
    return password, lines


def _sections(api, datastore: str) -> set[str]:
    return {str(n.get("ns") or "") for n in api.get(f"admin/datastore/{datastore}/namespace") or []}


def _allow(api, path: str, role: str, who: str) -> None:
    api.put("access/acl", {"path": path, "role": role, "auth-id": who, "propagate": 1})


@dataclass
class TeamBackups:
    """The backup server, as one team's server needs it."""
    server: str
    port: int
    datastore: str
    fingerprint: str
    address: str                     # the team server's own
    name: str                        # as people know it. Only used to name a new section
    key: str                         # stays the same when the server is renamed
    open: Callable[[], Any]          # log in to the backup server as USER
    pause: Callable[[float], None] = time.sleep

    def connected(self, storage: Optional[dict]) -> bool:
        """Is this storage (as Proxmox lists it) the one this server should have?"""
        return (storage is not None and storage.get("type") == "pbs"
                and storage.get("server") == self.server and storage.get("datastore") == self.datastore
                and str(storage.get("fingerprint") or "").upper() == self.fingerprint.upper()
                and str(storage.get("namespace") or "").startswith(f"{SECTION}/"))

    @property
    def job(self) -> dict:
        # Spread over the night, so the servers don't all start at once.
        minute = zlib.crc32(self.address.encode()) % 240
        return {"id": JOB, "storage": STORAGE, "all": 1, "mode": "snapshot", "enabled": 1,
                "schedule": f"{1 + minute // 60:02d}:{minute % 60:02d}",
                # A server that was off at night catches up when it is on again.
                "repeat-missed": 1, "prune-backups": "keep-all=1", "notes-template": "{{guestname}}",
                "comment": "Nightly backup of every VM and container (ForgeRange)"}

    def _section(self, api) -> str:
        """The section this server has already, or a name for a new one."""
        for path in _sections(api, self.datastore):
            parent, _, leaf = path.rpartition("/")
            if parent == SECTION and leaf.endswith(f"-{self.key}"):
                return leaf
        name = re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-")[:20].strip("-") or "server"
        api.post(f"admin/datastore/{self.datastore}/namespace",
                 {"name": f"{name}-{self.key}", "parent": SECTION})
        return f"{name}-{self.key}"

    def connect(self, proxmox) -> None:
        """Make the section and its token, and add the storage to the team's
        server. The token's secret goes straight there: ForgeRange doesn't keep it."""
        try:
            api = self.open()
        except SetupError as err:
            raise SetupError(f"Could not log in to the backup server ({err}). Connect it again under "
                             "Admin > Proxmox, then run this again.")
        section = self._section(api)
        token = f"{USER}!{section}"
        tokens = f"access/users/{USER}/token"
        if token in {t.get("tokenid") for t in api.get(tokens) or []}:
            api.delete(f"{tokens}/{section}")
        secret = str((api.post(f"{tokens}/{section}", {"comment": f"{self.name} ({self.address})"}) or {})
                     .get("value") or "")
        if not secret:
            raise SetupError("The backup server made the token but did not return its secret.")
        _allow(api, f"/datastore/{self.datastore}/{SECTION}/{section}", "DatastoreBackup", token)

        settings = {"port": self.port, "username": token, "password": secret, "fingerprint": self.fingerprint,
                    "namespace": f"{SECTION}/{section}", "content": "backup"}
        have = {s.get("storage"): s for s in proxmox.get("storage") or []}.get(STORAGE)
        try:
            if have and (have.get("server"), have.get("datastore")) == (self.server, self.datastore):
                proxmox.put(f"storage/{STORAGE}", settings)
                return
            if have:
                # Proxmox can't change these two on a storage. Only the entry goes, no backups.
                proxmox.delete(f"storage/{STORAGE}")
            self._add_storage(proxmox, {"storage": STORAGE, "type": "pbs", "server": self.server,
                                        "datastore": self.datastore, **settings})
        except SetupError as err:
            raise SetupError(str(err).replace(secret, "(secret)"))

    def _add_storage(self, proxmox, storage: dict) -> None:
        """Proxmox tries the token before it saves the storage, so wait until
        the backup server has noticed the token's rights."""
        for left in reversed(range(RIGHTS_TRIES)):
            try:
                proxmox.post("storage", storage)
                return
            except SetupError as err:
                if not left or "Cannot find datastore" not in str(err):
                    raise
            self.pause(RIGHTS_WAIT_S)


# ------------------------------------------------------------------ what the page shows

def usage(api, datastore: str) -> dict:
    """The datastore's space, and each team server's newest backup. Reads only."""
    row = next((r for r in api.get("status/datastore-usage") or [] if r.get("store") == datastore), None)
    if row is None or not row.get("total"):
        raise SetupError(f"ForgeRange's token can't see how full {datastore} is.")
    if row.get("error"):
        raise SetupError(str(row["error"])[:200])
    sections = []
    for path in sorted(p for p in _sections(api, datastore) if p.startswith(f"{SECTION}/")):
        groups = api.get(f"admin/datastore/{datastore}/groups", ns=path) or []
        sections.append({"section": path.split("/", 1)[1], "guests": len(groups),
                         "newest": max((int(g.get("last-backup") or 0) for g in groups), default=0) or None})
    return {"total": int(row["total"]), "used": int(row.get("used") or 0), "avail": int(row.get("avail") or 0),
            # A guess the backup server makes after a week. In the past (or 0): it isn't filling up.
            "full_at": row.get("estimated-full-date"), "sections": sections}
