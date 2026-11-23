# runtime/reconcile_node.py
#
#   python -m runtime.reconcile_node [node_id]                 one pass, then exit
#   python -m runtime.reconcile_node [node_id] --loop          pass every 300s, forever
#   python -m runtime.reconcile_node [node_id] --loop --interval 600

from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime, timezone
from uuid import UUID

from runtime.allocate_session import DEFAULT_NODE_ID
from runtime.proxmox_client import ProxmoxClient
from runtime.reconciler import reclaim_stale_claims, reconcile_node
from runtime.uow import RuntimeUnitOfWork

LOG = logging.getLogger(__name__)
DEFAULT_LOOP_INTERVAL_S = 300


def run_pass(node_id: UUID) -> dict:
    with RuntimeUnitOfWork() as uow:
        proxmox = ProxmoxClient(str(node_id))
        node_hostname = proxmox.discover_node_hostname()

        result = reconcile_node(
            uow,
            proxmox,
            node_hostname=node_hostname,
            node_id=node_id,
        )
        stale_result = reclaim_stale_claims(
            uow,
            proxmox,
            node_hostname=node_hostname,
            node_id=node_id,
        )

    return {"node_hostname": node_hostname, "result": result, "stale": stale_result}


def _report(node_id: UUID, out: dict) -> None:
    print("=== ForgeRange Reconciler ===")
    print(f"Node ID:         {node_id}")
    print(f"Node Hostname:   {out['node_hostname']}")
    print(f"Phantom rows cleared: {out['result']['phantom_rows']}")
    print(f"Orphan sessions torn down: {out['result']['orphans_cleaned']}")
    print(f"Stale claims reclaimed: {out['stale']['reclaimed']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m runtime.reconcile_node")
    parser.add_argument("node_id", nargs="?", type=UUID, default=DEFAULT_NODE_ID)
    parser.add_argument("--loop", action="store_true", help="run forever")
    parser.add_argument("--interval", type=int, default=DEFAULT_LOOP_INTERVAL_S)
    args = parser.parse_args(argv)

    if not args.loop:
        _report(args.node_id, run_pass(args.node_id))
        return 0

    from runtime.heartbeat import Heartbeat

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    hb = Heartbeat("reconciler").start()
    LOG.info("Reconciler loop started (every %ss)", args.interval)
    while True:
        try:
            out = run_pass(args.node_id)
            LOG.info("reconciled: %s %s", out["result"], out["stale"])
            hb.set_detail(
                last_cycle_at=datetime.now(timezone.utc).isoformat(),
                phantom_rows=out["result"]["phantom_rows"],
                orphans_cleaned=out["result"]["orphans_cleaned"],
                stale_reclaimed=out["stale"]["reclaimed"],
            )
        except Exception:
            LOG.exception("Reconciler pass failed")
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
