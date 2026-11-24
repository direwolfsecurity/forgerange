-- 014_session_event_types.sql
--
-- The transform engine (docs/design/transform_engine.md, piece D4) records what
-- it builds on the session timeline. session_events.event_type is a closed set
-- (started, provisioned, marked_done, stopped, error), so the engine's events
-- need their own values or the database rejects every one of them:
--
--   guest_ready        a guest's agent answered and boot settled (cloud-init state)
--   guest_not_ready    the agent never answered; nothing was built
--   transform_applied  one step applied and verified in the guest
--   transform_failed   one step failed; the reason is in metadata_json
--   framing_applied    the whole plan applied; metadata_json holds the deployed
--                      facts (what is listening where)
--
-- A provisioning failure is recorded with the existing 'error' type.
--
-- These events can contain the answer (a moved port, a banner). The completion
-- report hides them from students; staff see them.
--
-- Additive: widens a CHECK constraint, changes no data. Apply BEFORE starting a
-- session worker that includes the engine, or every engine event is rejected.

ALTER TABLE forgerange.session_events
    DROP CONSTRAINT session_events_event_type_check;

ALTER TABLE forgerange.session_events
    ADD CONSTRAINT session_events_event_type_check
    CHECK (event_type = ANY (ARRAY[
        'started'::text, 'provisioned'::text, 'marked_done'::text, 'stopped'::text, 'error'::text,
        'guest_ready'::text, 'guest_not_ready'::text, 'transform_applied'::text,
        'transform_failed'::text, 'framing_applied'::text
    ]));
