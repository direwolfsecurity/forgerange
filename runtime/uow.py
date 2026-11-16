# runtime/uow.py

from __future__ import annotations

from app.db import SessionLocal
from runtime.repositories.network_bridge_repository import NetworkBridgeRepository
from runtime.repositories.session_repository import SessionRepository
from runtime.repositories.session_event_repository import SessionEventRepository
from runtime.repositories.session_vm_allocation_repository import (
    SessionVMAllocationRepository,
)
from runtime.repositories.proxmox_vm_repository import ProxmoxVMRepository

class RuntimeUnitOfWork:
    def __init__(self):
        self.db = SessionLocal()
        self.sessions = SessionRepository(self.db)
        self.network_bridges = NetworkBridgeRepository(self.db)
        self.session_vm_allocations = SessionVMAllocationRepository(self.db)
        self.proxmox_vms = ProxmoxVMRepository(self.db)
        self.session_events = SessionEventRepository(self.db)
    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            self.close()