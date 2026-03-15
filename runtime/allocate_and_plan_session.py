# runtime/allocate_and_plan_session.py

from __future__ import annotations

import sys
from uuid import UUID

from runtime.session_allocator import SessionAllocator, print_allocation
from runtime.session_provisioner import (
    SessionProvisioner,
    print_provisioning_plan,
)
from runtime.uow import RuntimeUnitOfWork


DEFAULT_NODE_ID = UUID("a3a34068-fa9c-4077-9854-41e4e25b74ad")


def main() -> int:
    if len(sys.argv) != 3:
        print(
            "Usage: python -m runtime.allocate_and_plan_session "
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

        provisioner = SessionProvisioner(uow=uow)
        provisioning_plan = provisioner.persist_planned_allocations(allocation)

        print_provisioning_plan(provisioning_plan)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())