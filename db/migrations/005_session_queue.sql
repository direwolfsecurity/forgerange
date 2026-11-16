-- 005_session_queue.sql
--
-- Session entry queue. Three changes:
--
-- 1. Replace the full UNIQUE(participant_id) on experience_sessions with a
--    partial unique index on active state — the design doc has specced this
--    since the first pass in this arc. A full unique meant a participant
--    could never have a second session, ever, even after their first one
--    completed. Now: at most one ACTIVE session per participant, unlimited
--    completed history (repeat play needs no manual DB surgery). Also adds
--    'queued' to the state walk (queued -> starting -> running -> stopping ->
--    stopped/error; 'starting' already covers the granular
--    session_vm_allocations.provision_state clone/configure/start walk).
--
-- 2. queue_claimed_at: when a worker claims a queued session (moves it to
--    'starting'), so a dead worker's claim can be detected as stale and
--    reclaimed (see runtime/reconciler.py's reclaim_stale_claims).
--
-- 3. proxmox_nodes.max_concurrent_sessions: the classroom-scale governor —
--    how many sessions may be starting/running on a node at once. Lives on
--    the node as data, not a literal in code, so a future multi-node
--    scheduler can give different nodes different caps with no code change.

ALTER TABLE forgerange.experience_sessions
  DROP CONSTRAINT experience_sessions_participant_id_key;

ALTER TABLE forgerange.experience_sessions
  DROP CONSTRAINT experience_sessions_state_check,
  ADD CONSTRAINT experience_sessions_state_check
    CHECK (state = ANY (ARRAY['queued'::text, 'starting'::text, 'running'::text, 'stopping'::text, 'stopped'::text, 'error'::text]));

CREATE UNIQUE INDEX experience_sessions_active_participant_uidx
  ON forgerange.experience_sessions (participant_id)
  WHERE state NOT IN ('stopped', 'error');

ALTER TABLE forgerange.experience_sessions
  ADD COLUMN queue_claimed_at timestamp with time zone;

ALTER TABLE forgerange.proxmox_nodes
  ADD COLUMN max_concurrent_sessions integer NOT NULL DEFAULT 6;
