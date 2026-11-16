# runtime/repositories/session_vm_allocation_repository.py

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SessionVMAllocationRecord:
    id: UUID
    session_id: UUID
    proxmox_vm_id: UUID
    role: str
    template_name: str
    bridge_name: str
    assigned_ip: str | None
    hostname: str | None
    provision_state: str
    created_at: datetime
    updated_at: datetime


class SessionVMAllocationRepository:
    """
    Repository for forgerange.session_vm_allocations.

    This table links a concrete Proxmox VM inventory row to a specific
    experience session runtime allocation.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # Create
    # ---------------------------------------------------------

    def create_planned_vm(
        self,
        *,
        session_id: UUID,
        proxmox_vm_id: UUID,
        role: str,
        template_name: str,
        bridge_name: str,
        assigned_ip: str | None,
        hostname: str | None,
    ) -> SessionVMAllocationRecord:
        sql = text(
            """
            INSERT INTO forgerange.session_vm_allocations (
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state
            )
            VALUES (
                :session_id,
                :proxmox_vm_id,
                :role,
                :template_name,
                :bridge_name,
                CAST(:assigned_ip AS inet),
                :hostname,
                'planned'
            )
            RETURNING
                id,
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state,
                created_at,
                updated_at
            """
        )

        row = self.db.execute(
            sql,
            {
                "session_id": session_id,
                "proxmox_vm_id": proxmox_vm_id,
                "role": role,
                "template_name": template_name,
                "bridge_name": bridge_name,
                "assigned_ip": assigned_ip,
                "hostname": hostname,
            },
        ).mappings().one()

        return self._row_to_record(row)

    # ---------------------------------------------------------
    # Reads
    # ---------------------------------------------------------

    def get_by_id(self, allocation_id: UUID) -> SessionVMAllocationRecord | None:
        sql = text(
            """
            SELECT
                id,
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state,
                created_at,
                updated_at
            FROM forgerange.session_vm_allocations
            WHERE id = :allocation_id
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"allocation_id": allocation_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def list_for_session(self, session_id: UUID) -> list[SessionVMAllocationRecord]:
        sql = text(
            """
            SELECT
                id,
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state,
                created_at,
                updated_at
            FROM forgerange.session_vm_allocations
            WHERE session_id = :session_id
            ORDER BY
                CASE role
                    WHEN 'participant' THEN 1
                    WHEN 'target' THEN 2
                    WHEN 'sensor' THEN 3
                    ELSE 99
                END,
                created_at
            """
        )

        rows = self.db.execute(
            sql,
            {"session_id": session_id},
        ).mappings().all()

        return [self._row_to_record(row) for row in rows]

    def get_by_proxmox_vm_id(
        self,
        proxmox_vm_id: UUID,
    ) -> SessionVMAllocationRecord | None:
        sql = text(
            """
            SELECT
                id,
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state,
                created_at,
                updated_at
            FROM forgerange.session_vm_allocations
            WHERE proxmox_vm_id = :proxmox_vm_id
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"proxmox_vm_id": proxmox_vm_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_by_session_and_role(
        self,
        session_id: UUID,
        role: str,
    ) -> list[SessionVMAllocationRecord]:
        sql = text(
            """
            SELECT
                id,
                session_id,
                proxmox_vm_id,
                role,
                template_name,
                bridge_name,
                assigned_ip,
                hostname,
                provision_state,
                created_at,
                updated_at
            FROM forgerange.session_vm_allocations
            WHERE session_id = :session_id
              AND role = :role
            ORDER BY created_at
            """
        )

        rows = self.db.execute(
            sql,
            {
                "session_id": session_id,
                "role": role,
            },
        ).mappings().all()

        return [self._row_to_record(row) for row in rows]

    # ---------------------------------------------------------
    # Updates
    # ---------------------------------------------------------

    def update_provision_state(
        self,
        allocation_id: UUID,
        provision_state: str,
    ) -> None:
        sql = text(
            """
            UPDATE forgerange.session_vm_allocations
            SET
                provision_state = :provision_state,
                updated_at = now()
            WHERE id = :allocation_id
            """
        )

        self.db.execute(
            sql,
            {
                "allocation_id": allocation_id,
                "provision_state": provision_state,
            },
        )

    def mark_cloning(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "cloning")

    def mark_configured(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "configured")

    def mark_starting(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "starting")

    def mark_running(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "running")

    def mark_stopping(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "stopping")

    def mark_stopped(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "stopped")

    def mark_destroyed(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "destroyed")

    def mark_error(self, allocation_id: UUID) -> None:
        self.update_provision_state(allocation_id, "error")

    # ---------------------------------------------------------
    # Deletes
    # ---------------------------------------------------------

    def delete_by_id(self, allocation_id: UUID) -> None:
        sql = text(
            """
            DELETE FROM forgerange.session_vm_allocations
            WHERE id = :allocation_id
            """
        )
        self.db.execute(sql, {"allocation_id": allocation_id})

    def delete_for_session(self, session_id: UUID) -> None:
        sql = text(
            """
            DELETE FROM forgerange.session_vm_allocations
            WHERE session_id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    # ---------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------

    @staticmethod
    def _row_to_record(row) -> SessionVMAllocationRecord:
        assigned_ip = row["assigned_ip"]
        if assigned_ip is not None:
            assigned_ip = str(assigned_ip)

        return SessionVMAllocationRecord(
            id=row["id"],
            session_id=row["session_id"],
            proxmox_vm_id=row["proxmox_vm_id"],
            role=row["role"],
            template_name=row["template_name"],
            bridge_name=row["bridge_name"],
            assigned_ip=assigned_ip,
            hostname=row["hostname"],
            provision_state=row["provision_state"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
    def update_runtime_network(
        self,
        allocation_id: UUID,
        *,
        assigned_ip: str | None = None,
        hostname: str | None = None,
    ) -> None:
        sql = text(
            """
            UPDATE forgerange.session_vm_allocations
            SET
                assigned_ip = COALESCE(CAST(:assigned_ip AS inet), assigned_ip),
                hostname = COALESCE(:hostname, hostname),
                updated_at = now()
            WHERE id = :allocation_id
            """
        )

        self.db.execute(
            sql,
            {
                "allocation_id": allocation_id,
                "assigned_ip": assigned_ip,
                "hostname": hostname,
            },
        )