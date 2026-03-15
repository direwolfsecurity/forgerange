# runtime/repositories/session_repository.py

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from runtime.session_allocator import (
    AllocationConflictError,
    ExperienceSessionRecord,
)


NON_TERMINAL_STATES = ("starting", "running", "stopping")
ALL_SESSION_STATES = ("starting", "running", "stopping", "stopped", "error")


class SessionRepository:
    """
    Repository for forgerange.experience_sessions.

    Notes:
    - Current schema has a UNIQUE constraint on participant_id.
    - That means only one row per participant can exist unless old rows are deleted.
    - The allocator still checks for a non-terminal session first because that is
      the intended business rule, even though the DB is stricter.
    """

    def __init__(self, db: Session):
        self.db = db

    # ---------------------------------------------------------
    # Read helpers
    # ---------------------------------------------------------

    def get_active_session_for_participant(
        self,
        participant_id: UUID,
    ) -> ExperienceSessionRecord | None:
        sql = text(
            """
            SELECT
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at
            FROM forgerange.experience_sessions
            WHERE participant_id = :participant_id
              AND state IN :non_terminal_states
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).bindparams(non_terminal_states=NON_TERMINAL_STATES)

        row = self.db.execute(
            sql,
            {"participant_id": participant_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def get_session_by_id(self, session_id: UUID) -> ExperienceSessionRecord | None:
        sql = text(
            """
            SELECT
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at
            FROM forgerange.experience_sessions
            WHERE id = :session_id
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

    def get_latest_session_for_participant(
        self,
        participant_id: UUID,
    ) -> ExperienceSessionRecord | None:
        sql = text(
            """
            SELECT
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at
            FROM forgerange.experience_sessions
            WHERE participant_id = :participant_id
            ORDER BY created_at DESC
            LIMIT 1
            """
        )

        row = self.db.execute(
            sql,
            {"participant_id": participant_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    # ---------------------------------------------------------
    # Write helpers
    # ---------------------------------------------------------

    def create_starting_session(
        self,
        *,
        experience_id: UUID,
        participant_id: UUID,
        proxmox_node_id: UUID,
    ) -> ExperienceSessionRecord:
        """
        Create a new session row in 'starting'.

        Important:
        The current schema has UNIQUE(participant_id), so this will fail if
        any prior session row exists for the participant.
        """
        sql = text(
            """
            INSERT INTO forgerange.experience_sessions (
                experience_id,
                participant_id,
                state,
                proxmox_node_id
            )
            VALUES (
                :experience_id,
                :participant_id,
                'starting',
                :proxmox_node_id
            )
            RETURNING
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at
            """
        )

        try:
            row = self.db.execute(
                sql,
                {
                    "experience_id": experience_id,
                    "participant_id": participant_id,
                    "proxmox_node_id": proxmox_node_id,
                },
            ).mappings().one()

        except IntegrityError as exc:
            raise AllocationConflictError(
                "Could not create session row. "
                "A session may already exist for this participant due to the "
                "UNIQUE(participant_id) constraint."
            ) from exc

        return self._row_to_record(row)

    def mark_running(self, session_id: UUID) -> None:
        sql = text(
            """
            UPDATE forgerange.experience_sessions
            SET
                state = 'running',
                started_at = COALESCE(started_at, now())
            WHERE id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    def mark_stopping(self, session_id: UUID) -> None:
        sql = text(
            """
            UPDATE forgerange.experience_sessions
            SET state = 'stopping'
            WHERE id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    def mark_stopped(self, session_id: UUID) -> None:
        sql = text(
            """
            UPDATE forgerange.experience_sessions
            SET
                state = 'stopped',
                ended_at = COALESCE(ended_at, now())
            WHERE id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    def mark_error(self, session_id: UUID) -> None:
        sql = text(
            """
            UPDATE forgerange.experience_sessions
            SET
                state = 'error',
                ended_at = COALESCE(ended_at, now())
            WHERE id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    def delete_session(self, session_id: UUID) -> None:
        sql = text(
            """
            DELETE FROM forgerange.experience_sessions
            WHERE id = :session_id
            """
        )
        self.db.execute(sql, {"session_id": session_id})

    # ---------------------------------------------------------
    # Internal helpers
    # ---------------------------------------------------------

    @staticmethod
    def _row_to_record(row) -> ExperienceSessionRecord:
        return ExperienceSessionRecord(
            id=row["id"],
            experience_id=row["experience_id"],
            participant_id=row["participant_id"],
            state=row["state"],
            proxmox_node_id=row["proxmox_node_id"],
            created_at=row["created_at"],
        )