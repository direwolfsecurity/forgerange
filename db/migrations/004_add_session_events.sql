-- 004_add_session_events.sql
--
-- Append-only session timeline, alongside experience_sessions.state rather
-- than growing its CHECK constraint: marked_done is a distinct signal from
-- stopped (teardown may finish moments later; a session can be marked done
-- and still be mid-teardown), so this is a satellite log, not a new
-- terminal state. actor_type records who triggered the event (nullable for
-- system-only events like provisioned).

CREATE TABLE forgerange.session_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE,
    event_type text NOT NULL,
    actor_type text,
    occurred_at timestamp with time zone NOT NULL DEFAULT now(),
    metadata_json jsonb,
    CONSTRAINT session_events_event_type_check
        CHECK (event_type = ANY (ARRAY['started'::text, 'provisioned'::text, 'marked_done'::text, 'stopped'::text, 'error'::text])),
    CONSTRAINT session_events_actor_type_check
        CHECK (actor_type IS NULL OR actor_type = ANY (ARRAY['participant'::text, 'instructor'::text, 'timeout'::text, 'system'::text]))
);

CREATE INDEX session_events_session_id_idx ON forgerange.session_events (session_id, occurred_at);
