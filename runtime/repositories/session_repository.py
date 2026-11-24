# runtime/repositories/session_repository.py

from __future__ import annotations

import json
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


NON_TERMINAL_STATES = ("queued", "starting", "running", "stopping")
ALL_SESSION_STATES = ("queued", "starting", "running", "stopping", "stopped", "error")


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
                created_at,
                started_at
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
                created_at,
                started_at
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
                created_at,
                started_at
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

    def list_stale_claims(
        self,
        proxmox_node_id: UUID,
        staleness_threshold_s: int,
    ) -> list[ExperienceSessionRecord]:
        """
        Sessions claimed (moved queued -> starting) more than
        staleness_threshold_s seconds ago and still 'starting' — a worker
        that died mid-provision. See runtime/reconciler.py's
        reclaim_stale_claims.
        """
        sql = text(
            """
            SELECT
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at,
                started_at
            FROM forgerange.experience_sessions
            WHERE proxmox_node_id = :proxmox_node_id
              AND state = 'starting'
              AND queue_claimed_at IS NOT NULL
              AND queue_claimed_at < now() - make_interval(secs => :staleness_threshold_s)
            ORDER BY queue_claimed_at
            """
        )
        rows = self.db.execute(
            sql,
            {
                "proxmox_node_id": proxmox_node_id,
                "staleness_threshold_s": staleness_threshold_s,
            },
        ).mappings().all()
        return [self._row_to_record(row) for row in rows]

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
                created_at,
                started_at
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

    def get_framing(self, session_id: UUID) -> dict | None:
        """The difficulty framing recorded when the session started (migration
        013), or None for a session with none."""
        row = self.db.execute(
            text("SELECT framing FROM forgerange.experience_sessions WHERE id = :id"),
            {"id": session_id},
        ).one_or_none()
        return row[0] if row else None

    def create_queued_session(
        self,
        *,
        experience_id: UUID,
        participant_id: UUID,
        proxmox_node_id: UUID,
        framing: dict | None = None,
    ) -> ExperienceSessionRecord:
        """
        `framing`, if given, is the resolved difficulty framing to record on the
        session (migration 013; immutable afterwards): dreyfus_level,
        instruction_level, environment_level, perspective, framing_source,
        framing_assigned_by, framing (snapshot dict), framing_hash.

        Create a new session row in 'queued'. The partial unique index
        (experience_sessions_active_participant_uidx, migration 005) is what
        actually enforces "one active session per participant" — this method
        just surfaces that as AllocationConflictError instead of a raw
        IntegrityError.
        """
        # The framing columns are only named when there is a framing, so a
        # session with none inserts exactly as it always did.
        extra_cols, extra_vals = "", ""
        params = {
            "experience_id": experience_id,
            "participant_id": participant_id,
            "proxmox_node_id": proxmox_node_id,
        }
        if framing is not None:
            extra_cols = (
                ", dreyfus_level, instruction_level, environment_level, perspective,"
                " framing_source, framing_assigned_by, framing, framing_hash"
            )
            extra_vals = (
                ", :dreyfus_level, :instruction_level, :environment_level, :perspective,"
                " :framing_source, :framing_assigned_by, CAST(:framing AS jsonb), :framing_hash"
            )
            params.update({**framing, "framing": json.dumps(framing["framing"])})

        sql = text(
            f"""
            INSERT INTO forgerange.experience_sessions (
                experience_id,
                participant_id,
                state,
                proxmox_node_id{extra_cols}
            )
            VALUES (
                :experience_id,
                :participant_id,
                'queued',
                :proxmox_node_id{extra_vals}
            )
            RETURNING
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at,
                started_at
            """
        )

        try:
            row = self.db.execute(sql, params).mappings().one()

        except IntegrityError as exc:
            raise AllocationConflictError(
                "Could not create session row. "
                "This participant already has an active session "
                "(experience_sessions_active_participant_uidx)."
            ) from exc

        return self._row_to_record(row)

    def claim_next_queued(
        self,
        proxmox_node_id: UUID,
    ) -> ExperienceSessionRecord | None:
        """
        Atomically claim the oldest queued session for a node, subject to
        the node's max_concurrent_sessions cap, and move it to 'starting'.

        FOR UPDATE SKIP LOCKED (same primitive as
        NetworkBridgeRepository.get_available_bridge_for_node) protects the
        claimed row from being claimed twice. That alone doesn't protect the
        *capacity count* though — two workers could both see "5 of 6 active"
        and both claim a 6th. pg_advisory_xact_lock, scoped to this node,
        serializes exactly that check; it releases automatically when the
        caller commits (or rolls back) the transaction this call runs in.

        Returns None if there's nothing queued, or the node is at capacity.
        """
        self.db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:node_id))"),
            {"node_id": str(proxmox_node_id)},
        )

        sql = text(
            """
            WITH cap AS (
                SELECT max_concurrent_sessions
                FROM forgerange.proxmox_nodes
                WHERE id = :proxmox_node_id
            ), active_count AS (
                SELECT count(*) AS n
                FROM forgerange.experience_sessions
                WHERE proxmox_node_id = :proxmox_node_id
                  AND state IN ('starting', 'running', 'stopping')
            ), next_queued AS (
                SELECT id
                FROM forgerange.experience_sessions
                WHERE proxmox_node_id = :proxmox_node_id
                  AND state = 'queued'
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE forgerange.experience_sessions
            SET state = 'starting', queue_claimed_at = now()
            WHERE id = (
                SELECT id FROM next_queued
                WHERE (SELECT n FROM active_count) < (SELECT max_concurrent_sessions FROM cap)
            )
            RETURNING
                id,
                experience_id,
                participant_id,
                state,
                proxmox_node_id,
                created_at,
                started_at
            """
        )

        row = self.db.execute(
            sql,
            {"proxmox_node_id": proxmox_node_id},
        ).mappings().first()

        if row is None:
            return None

        return self._row_to_record(row)

    def count_ahead_in_queue(
        self,
        proxmox_node_id: UUID,
        created_at: datetime,
    ) -> int:
        sql = text(
            """
            SELECT count(*) AS n
            FROM forgerange.experience_sessions
            WHERE proxmox_node_id = :proxmox_node_id
              AND state = 'queued'
              AND created_at < :created_at
            """
        )
        row = self.db.execute(
            sql,
            {"proxmox_node_id": proxmox_node_id, "created_at": created_at},
        ).mappings().one()
        return int(row["n"])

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
            started_at=row["started_at"],
        )