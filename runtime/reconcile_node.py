# runtime/reconcile_node.py

from __future__ import annotations

import sys
from uuid import UUID

from runtime.allocate_session import DEFAULT_NODE_ID
from runtime.proxmox_client import ProxmoxClient
from runtime.reconciler import reclaim_stale_claims, reconcile_node
from runtime.uow import RuntimeUnitOfWork


def main() -> int:
    if len(sys.argv) not in (1, 2):
        print("Usage: python -m runtime.reconcile_node [node_id]")
        return 1

    node_id = UUID(sys.argv[1]) if len(sys.argv) == 2 else DEFAULT_NODE_ID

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

    print("=== ForgeRange Reconciler ===")
    print(f"Node ID:         {node_id}")
    print(f"Node Hostname:   {node_hostname}")
    print(f"Phantom rows cleared: {result['phantom_rows']}")
    print(f"Orphan sessions torn down: {result['orphans_cleaned']}")
    print(f"Stale claims reclaimed: {stale_result['reclaimed']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
