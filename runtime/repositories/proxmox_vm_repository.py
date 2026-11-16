# runtime/repositories/proxmox_vm_repository.py

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ProxmoxVMRecord:
    id: UUID
    node_id: UUID
    vm_id: int | None
    ct_id: int | None
    vm_type: str
    name: str | None
    hostname: str | None
    role: str
    power_state: str | None
    is_managed: bool
    created_at: datetime
    updated_at: datetime


class ProxmoxVMRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, proxmox_vm_id: UUID) -> ProxmoxVMRecord | None:
        sql = text(
            """
            SELECT
                id,
                node_id,
                vm_id,
                ct_id,
                vm_type,
                name,
                hostname,
                role,
                power_state,
                is_managed,
                created_at,
                updated_at
            FROM forgerange.proxmox_vms
            WHERE id = :proxmox_vm_id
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

    def list_managed_for_node(self, node_id: UUID) -> list[ProxmoxVMRecord]:
        sql = text(
            """
            SELECT
                id,
                node_id,
                vm_id,
                ct_id,
                vm_type,
                name,
                hostname,
                role,
                power_state,
                is_managed,
                created_at,
                updated_at
            FROM forgerange.proxmox_vms
            WHERE node_id = :node_id
              AND is_managed = TRUE
            ORDER BY created_at
            """
        )

        rows = self.db.execute(
            sql,
            {"node_id": node_id},
        ).mappings().all()

        return [self._row_to_record(row) for row in rows]

    def mark_unmanaged(self, proxmox_vm_id: UUID) -> None:
        sql = text(
            """
            UPDATE forgerange.proxmox_vms
            SET
                is_managed = FALSE,
                power_state = 'destroyed',
                updated_at = now()
            WHERE id = :proxmox_vm_id
            """
        )
        self.db.execute(sql, {"proxmox_vm_id": proxmox_vm_id})

    def get_by_node_and_vm_id(
        self,
        *,
        node_id: UUID,
        vm_id: int,
    ) -> ProxmoxVMRecord | None:
        sql = text(
            """
            SELECT
                id,
                node_id,
                vm_id,
                ct_id,
                vm_type,
                name,
                hostname,
                role,
                power_state,
                is_managed,
                created_at,
                updated_at
            FROM forgerange.proxmox_vms
            WHERE node_id = :node_id
              AND vm_id = :vm_id
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"node_id": node_id, "vm_id": vm_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def create_managed_vm(
        self,
        *,
        node_id: UUID,
        vm_id: int,
        vm_type: str,
        name: str,
        hostname: str | None,
        role: str,
        assigned_ip: str | None,
        power_state: str | None = None,
    ) -> ProxmoxVMRecord:
        sql = text(
            """
            INSERT INTO forgerange.proxmox_vms (
                node_id,
                vm_id,
                ct_id,
                vm_type,
                name,
                hostname,
                role,
                power_state,
                is_managed,
                ip_addresses
            )
            VALUES (
                :node_id,
                :vm_id,
                NULL,
                :vm_type,
                :name,
                :hostname,
                :role,
                :power_state,
                TRUE,
                CASE
                    WHEN :assigned_ip IS NULL THEN NULL
                    ELSE ARRAY[CAST(:assigned_ip AS inet)]
                END
            )
            RETURNING
                id,
                node_id,
                vm_id,
                ct_id,
                vm_type,
                name,
                hostname,
                role,
                power_state,
                is_managed,
                created_at,
                updated_at
            """
        )

        row = self.db.execute(
            sql,
            {
                "node_id": node_id,
                "vm_id": vm_id,
                "vm_type": vm_type,
                "name": name,
                "hostname": hostname,
                "role": role,
                "power_state": power_state,
                "assigned_ip": assigned_ip,
            },
        ).mappings().one()

        return self._row_to_record(row)

    def update_power_state(
        self,
        proxmox_vm_id: UUID,
        power_state: str,
    ) -> None:
        sql = text(
            """
            UPDATE forgerange.proxmox_vms
            SET
                power_state = :power_state,
                updated_at = now()
            WHERE id = :proxmox_vm_id
            """
        )
        self.db.execute(
            sql,
            {
                "proxmox_vm_id": proxmox_vm_id,
                "power_state": power_state,
            },
        )

    @staticmethod
    def _row_to_record(row) -> ProxmoxVMRecord:
        return ProxmoxVMRecord(
            id=row["id"],
            node_id=row["node_id"],
            vm_id=row["vm_id"],
            ct_id=row["ct_id"],
            vm_type=row["vm_type"],
            name=row["name"],
            hostname=row["hostname"],
            role=row["role"],
            power_state=row["power_state"],
            is_managed=row["is_managed"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )