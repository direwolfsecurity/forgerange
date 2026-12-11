# runtime/practice_templates.py
#
# Runs the template copy (app/services/practice/template_sync.py) over every
# practice server ForgeRange has, for the templates the active labs need.
# Used two ways:
#
#   - the Practice lab worker, every SYNC_EVERY_S, so a new lab's template
#     reaches every practice server without anyone clicking anything
#   - Admin > Proxmox > Lab templates > "Copy to every server now"
#
# Only one copy runs at a time across both (a Postgres advisory lock).

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Callable, Iterator
from uuid import UUID

from sqlalchemy import text

from app.models import ContentPack
from app.models.proxmox_node import ProxmoxNode
from app.services.practice.template_sync import Server, SyncReport, TemplateSync, wanted_templates

LOG = logging.getLogger("practice_templates")

SYNC_EVERY_S = 15 * 60
LOCK_KEY = 7317001          # any fixed number: "the template copy is running"


class TokenApi:
    """template_sync.ServerApi over a ProxmoxClient (the server's forgerange token)."""

    def __init__(self, client: Any):
        self.client = client

    def get(self, path: str, **params) -> Any:
        return self.client.api_get(path, **params)

    def post(self, path: str, data: dict | None = None) -> Any:
        return self.client.api_post(path, data)

    def delete(self, path: str, **params) -> Any:
        return self.client.api_delete(path, **params)

    def wait_task(self, node: str, upid: str, timeout_s: int) -> None:
        self.client.wait_for_task(upid, node_hostname=node, timeout_s=timeout_s, poll_interval_s=3.0)


@contextmanager
def copy_lock(session_factory) -> Iterator[bool]:
    """True while this process holds the lock; False when another copy is running."""
    with session_factory() as db:
        try:
            got = bool(db.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}).scalar())
        except Exception:  # noqa: BLE001 - not Postgres (tests): no lock needed
            got = True
            db.rollback()
            yield got
            return
        try:
            yield got
        finally:
            if got:
                try:
                    db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
                except Exception:  # noqa: BLE001
                    pass


def lab_template_names(db) -> set[str]:
    packs = db.query(ContentPack).filter(ContentPack.type == "lab", ContentPack.active.is_(True)).all()
    return wanted_templates([p.settings or {} for p in packs])


def practice_servers(db, pve_factory: Callable[[UUID], Any]) -> tuple[list[Server], list[str]]:
    servers: list[Server] = []
    problems: list[str] = []
    nodes = db.query(ProxmoxNode).filter(ProxmoxNode.practice_labs.is_(True)).order_by(ProxmoxNode.name).all()
    for node in nodes:
        try:
            client = pve_factory(node.id)
            servers.append(Server(name=node.name, node=client.discover_node_hostname(), api=TokenApi(client)))
        except Exception as e:  # noqa: BLE001 - an unreachable server is skipped and reported
            problems.append(f"{node.name}: cannot be reached ({e.__class__.__name__})")
    return servers, problems


def sync_templates(session_factory, pve_factory: Callable[[UUID], Any], *, copy: bool = True,
                   say: Callable[[str], None] = lambda text: None) -> SyncReport | None:
    """copy=False only looks. None when another copy is already running."""
    if not copy:
        return _sync(session_factory, pve_factory, copy=False, say=say)
    with copy_lock(session_factory) as got:
        if not got:
            return None
        return _sync(session_factory, pve_factory, copy=True, say=say)


def _sync(session_factory, pve_factory, *, copy: bool, say) -> SyncReport:
    with session_factory() as db:
        wanted = lab_template_names(db)
        servers, problems = practice_servers(db, pve_factory)
    report = TemplateSync(servers, wanted, say=say).run(copy=copy)
    report.problems = problems + report.problems
    for name in list(report.templates):
        for problem in problems:
            report.mark(name, problem.split(":", 1)[0], "unknown")
    return report


def log_template_copy(session_factory, report, *, actor_id) -> None:
    """One admin log line when the copy did something (Admin > Logs)."""
    restored = [f"{name} to {server}" for name, where in sorted(report.templates.items())
                for server, state in sorted(where.items()) if state == "restored"]
    failed = [f"{name} on {server}" for name, where in sorted(report.templates.items())
              for server, state in sorted(where.items()) if state in ("failed", "blocked")]
    if not (restored or report.backed_up or failed):
        return
    parts = []
    if report.backed_up:
        parts.append("backed up " + ", ".join(report.backed_up))
    if restored:
        parts.append("restored " + ", ".join(restored))
    if failed:
        parts.append("could not copy " + ", ".join(failed))
    try:
        from app.services.operations.admin_log import log_admin
        with session_factory() as db:
            log_admin(db, actor_id=actor_id, kind="templates.copy", ok=not failed,
                      detail="Lab templates: " + "; ".join(parts))
            db.commit()
    except Exception:  # noqa: BLE001 - the log line never stops the copy
        LOG.exception("could not write the template copy to the admin log")
