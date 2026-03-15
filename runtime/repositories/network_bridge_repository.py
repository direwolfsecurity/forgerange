# runtime/repositories/network_bridge_repository.py

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from runtime.session_allocator import NetworkBridgeRecord


class NetworkBridgeRepository:
    """
    Repository for forgerange.network_bridges.

    Responsibilities:
    - Find an available bridge on a Proxmox node
    - Atomically reserve that bridge for an experience session
    - Release a bridge when a session is torn down
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # Read helpers
    # ---------------------------------------------------------

    def get_available_bridge_for_node(
        self,
        proxmox_node_id: UUID,
    ) -> NetworkBridgeRecord | None:
        """
        Return one available bridge for the node.

        FOR UPDATE SKIP LOCKED allows concurrent allocators to avoid
        selecting the same row during bridge selection.
        """
        sql = text(
            """
            SELECT
                id,
                proxmox_node_id,
                name,
                state,
                allocated_session_id
            FROM forgerange.network_bridges
            WHERE proxmox_node_id = :proxmox_node_id
              AND state = 'available'
              AND allocated_session_id IS NULL
            ORDER BY name
            FOR UPDATE SKIP LOCKED
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"proxmox_node_id": proxmox_node_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_bridge_by_id(self, bridge_id: UUID) -> NetworkBridgeRecord | None:
        sql = text(
            """
            SELECT
                id,
                proxmox_node_id,
                name,
                state,
                allocated_session_id
            FROM forgerange.network_bridges
            WHERE id = :bridge_id
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"bridge_id": bridge_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_bridge_for_session(self, session_id: UUID) -> NetworkBridgeRecord | None:
        sql = text(
            """
            SELECT
                id,
                proxmox_node_id,
                name,
                state,
                allocated_session_id
            FROM forgerange.network_bridges
            WHERE allocated_session_id = :session_id
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"session_id": session_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    # ---------------------------------------------------------
    # Write helpers
    # ---------------------------------------------------------

    def allocate_bridge(self, bridge_id: UUID, session_id: UUID) -> bool:
        """
        Atomically reserve a bridge.

        Returns True only if the bridge changed from:
            state='available' AND allocated_session_id IS NULL
        to:
            state='allocated' AND allocated_session_id=:session_id
        """
        sql = text(
            """
            UPDATE forgerange.network_bridges
            SET
                state = 'allocated',
                allocated_session_id = :session_id
            WHERE id = :bridge_id
              AND state = 'available'
              AND allocated_session_id IS NULL
            """
        )

        result = self.db.execute(
            sql,
            {
                "bridge_id": bridge_id,
                "session_id": session_id,
            },
        )

        return result.rowcount == 1

    def release_bridge(self, bridge_id: UUID) -> bool:
        """
        Release a bridge back to the available pool.

        Returns True only if one row was updated.
        """
        sql = text(
            """
            UPDATE forgerange.network_bridges
            SET
                state = 'available',
                allocated_session_id = NULL
            WHERE id = :bridge_id
              AND state = 'allocated'
            """
        )

        result = self.db.execute(
            sql,
            {"bridge_id": bridge_id},
        )

        return result.rowcount == 1

    def release_bridge_for_session(self, session_id: UUID) -> int:
        """
        Release any bridges associated with the session.

        Normally this should affect at most one row.
        Returns the number of rows updated.
        """
        sql = text(
            """
            UPDATE forgerange.network_bridges
            SET
                state = 'available',
                allocated_session_id = NULL
            WHERE allocated_session_id = :session_id
            """
        )

        result = self.db.execute(
            sql,
            {"session_id": session_id},
        )

        return result.rowcount or 0

    # ---------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------

    @staticmethod
    def _row_to_record(row) -> NetworkBridgeRecord:
        return NetworkBridgeRecord(
            id=row["id"],
            proxmox_node_id=row["proxmox_node_id"],
            name=row["name"],
            state=row["state"],
            allocated_session_id=row["allocated_session_id"],
        )