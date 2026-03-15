# runtime/allocate_and_provision_session.py

from __future__ import annotations

import sys
from uuid import UUID

from runtime.allocate_session import DEFAULT_NODE_ID
from runtime.proxmox_client import ProxmoxClient
from runtime.session_allocator import SessionAllocator, print_allocation
from runtime.session_provisioner import (
    SessionProvisioner,
    print_provisioning_result,
)
from runtime.uow import RuntimeUnitOfWork


def main() -> int:
    if len(sys.argv) != 3:
        print(
            "Usage: python -m runtime.allocate_and_provision_session "
            "<experience_id> <participant_id>"
        )
        return 1

    experience_id = UUID(sys.argv[1])
    participant_id = UUID(sys.argv[2])

    with RuntimeUnitOfWork() as uow:
        allocator = SessionAllocator(
            uow=uow,
            default_node_id=DEFAULT_NODE_ID,
        )
        allocation = allocator.allocate(
            experience_id=experience_id,
            participant_id=participant_id,
        )
        print_allocation(allocation)
        print("")

        proxmox = ProxmoxClient(str(DEFAULT_NODE_ID))
        provisioner = SessionProvisioner(
            uow=uow,
            proxmox_client=proxmox,
        )
        result = provisioner.provision(allocation)

        print_provisioning_result(result)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())