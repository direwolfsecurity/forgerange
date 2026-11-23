# runtime/node_health.py
#
# The one implementation of "is this Proxmox node reachable and are our
# credentials and its certificate still good?". The admin "Test connection"
# route and the background loop both call check_node(), so what the page shows
# is always what the loop would record.
#
# Standalone loop, like runtime/session_worker.py (no task-queue infra here):
#
#     python -m runtime.node_health            # forever, every 60s
#     python -m runtime.node_health --once     # one pass, then exit
#
# Statuses written to proxmox_nodes.status:
#   online | unreachable | auth_failed | tls_mismatch | decrypt_failed | error

from __future__ import annotations

import argparse
import logging
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from runtime.proxmox_client import (
    ProxmoxAuthFailed,
    ProxmoxDecryptFailed,
    ProxmoxTLSMismatch,
    ProxmoxUnreachable,
)
from runtime.proxmox_tls import fetch_fingerprint, host_port

LOG = logging.getLogger(__name__)

DEFAULT_INTERVAL_S = 60
# After a refused login (or undecryptable password), do not retry for this
# long: repeated bad logins can lock the Proxmox account, and the outcome will
# not change until someone fixes the stored credentials.
DEFAULT_BACKOFF_S = 600
BACKOFF_STATUSES = ("auth_failed", "decrypt_failed")


@dataclass
class NodeCheck:
    node_id: UUID
    status: str
    http_status: int  # what the API route answers with
    detail: str
    pinned: bool
    observed_fingerprint: Optional[str]


def _utc(dt: datetime) -> datetime:
    """The column is timestamptz but the ORM type is naive: a value read back
    is aware, one set in this session may be naive. Treat naive as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _default_make_client(node_id: str):
    from runtime.proxmox_client import ProxmoxClient

    return ProxmoxClient(node_id)


def _default_fetch_fp(api_url: str) -> str:
    host, port = host_port(api_url)
    return fetch_fingerprint(host, port)


def check_node(
    db: Session,
    node,
    *,
    make_client: Callable[[str], object] = _default_make_client,
    fetch_fp: Callable[[str], str] = _default_fetch_fp,
) -> NodeCheck:
    """Check one node, record status and last_checked, and commit."""
    try:
        observed = fetch_fp(node.api_url)
    except Exception:
        observed = None  # an unreachable node is reported by the login below

    # Constructing the client logs in: the single login path.
    try:
        make_client(str(node.id))
        status, http, detail = "online", 200, "Connection OK"
    except ProxmoxDecryptFailed:
        status, http, detail = "decrypt_failed", 500, "Failed to decrypt password"
    except ProxmoxTLSMismatch:
        status, http = "tls_mismatch", 502
        detail = "The node's certificate does not match the pinned fingerprint" + (
            f" (it now presents {observed})" if observed else ""
        )
    except ProxmoxUnreachable as e:
        status, http, detail = "unreachable", 503, f"Connection failed: {e}"
    except ProxmoxAuthFailed:
        status, http, detail = "auth_failed", 401, "Authentication failed"
    except Exception as e:
        status, http, detail = "error", 502, f"Proxmox login failed: {e}"

    node.status = status
    node.last_checked = datetime.now(timezone.utc)
    db.commit()

    return NodeCheck(
        node_id=node.id,
        status=status,
        http_status=http,
        detail=detail,
        pinned=bool(node.tls_fingerprint),
        observed_fingerprint=observed,
    )


def run_once(
    db: Session,
    *,
    make_client: Callable[[str], object] = _default_make_client,
    fetch_fp: Callable[[str], str] = _default_fetch_fp,
    backoff_s: int = DEFAULT_BACKOFF_S,
) -> list[NodeCheck]:
    """Check every node that is due. One node failing never stops the rest."""
    from app.models import ProxmoxNode

    now = datetime.now(timezone.utc)
    results: list[NodeCheck] = []
    for node in db.query(ProxmoxNode).order_by(ProxmoxNode.created_at).all():
        if (
            node.status in BACKOFF_STATUSES
            and node.last_checked is not None
            and now - _utc(node.last_checked) < timedelta(seconds=backoff_s)
        ):
            continue
        try:
            results.append(
                check_node(db, node, make_client=make_client, fetch_fp=fetch_fp)
            )
        except Exception:
            db.rollback()
            LOG.exception("Node health check crashed for node %s", node.id)
    return results


def run_forever(interval_s: int = DEFAULT_INTERVAL_S) -> None:
    from app.db import SessionLocal
    from runtime.heartbeat import Heartbeat

    LOG.info("Node health loop started (every %ss)", interval_s)
    hb = Heartbeat("node_health").start()
    while True:
        try:
            with SessionLocal() as db:
                results = run_once(db)
                for r in results:
                    LOG.info("node %s: %s", r.node_id, r.status)
            hb.set_detail(
                last_cycle_at=datetime.now(timezone.utc).isoformat(),
                nodes_checked=len(results),
            )
        except Exception:
            LOG.exception("Node health pass failed")
        time.sleep(interval_s)


def main() -> None:
    parser = argparse.ArgumentParser(description="Proxmox node health checker")
    parser.add_argument("--once", action="store_true", help="one pass, then exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.once:
        from app.db import SessionLocal

        with SessionLocal() as db:
            for r in run_once(db):
                print(f"{r.node_id}  {r.status}  {r.detail}")
        return
    run_forever(int(os.environ.get("NODE_HEALTH_INTERVAL_S", DEFAULT_INTERVAL_S)))


if __name__ == "__main__":
    main()
