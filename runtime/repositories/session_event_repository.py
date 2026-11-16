# runtime/repositories/session_event_repository.py

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SessionEventRecord:
    id: UUID
    session_id: UUID
    event_type: str
    actor_type: str | None
    occurred_at: datetime
    metadata_json: dict | None


class SessionEventRepository:
    """
    Repository for forgerange.session_events — an append-only timeline
    alongside experience_sessions.state (see migration 004 for why this is a
    satellite log rather than a new terminal state).
    """

    def __init__(self, db: Session):
        self.db = db

    def record_event(
        self,
        session_id: UUID,
        event_type: str,
        *,
        actor_type: str | None = None,
        metadata: dict | None = None,
    ) -> SessionEventRecord:
        sql = text(
            """
            INSERT INTO forgerange.session_events (
                session_id,
                event_type,
                actor_type,
                metadata_json
            )
            VALUES (
                :session_id,
                :event_type,
                :actor_type,
                CAST(:metadata_json AS jsonb)
            )
            RETURNING
                id,
                session_id,
                event_type,
                actor_type,
                occurred_at,
                metadata_json
            """
        )

        row = self.db.execute(
            sql,
            {
                "session_id": session_id,
                "event_type": event_type,
                "actor_type": actor_type,
                "metadata_json": json.dumps(metadata) if metadata is not None else None,
            },
        ).mappings().one()

        return self._row_to_record(row)

    def list_for_session(self, session_id: UUID) -> list[SessionEventRecord]:
        sql = text(
            """
            SELECT
                id,
                session_id,
                event_type,
                actor_type,
                occurred_at,
                metadata_json
            FROM forgerange.session_events
            WHERE session_id = :session_id
            ORDER BY occurred_at
            """
        )

        rows = self.db.execute(sql, {"session_id": session_id}).mappings().all()
        return [self._row_to_record(row) for row in rows]

    @staticmethod
    def _row_to_record(row) -> SessionEventRecord:
        return SessionEventRecord(
            id=row["id"],
            session_id=row["session_id"],
            event_type=row["event_type"],
            actor_type=row["actor_type"],
            occurred_at=row["occurred_at"],
            metadata_json=row["metadata_json"],
        )
