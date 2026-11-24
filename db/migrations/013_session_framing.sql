-- 013_session_framing.sql
--
-- Record what a session actually ran at, so a report can say "played at
-- <Dreyfus level>" and cite the deployed instruction level and environment
-- complexity instead of a creator or community difficulty rating.
-- Design: docs/design/difficulty_and_perspective.md.
--
-- 1. experience_sessions: the resolved framing, stored when the session is
--    created and IMMUTABLE afterwards (trigger). A session with no framing
--    (every existing one, and experiences with no profile) has all of it NULL
--    and is treated as novice by the evaluator, exactly as before.
--      dreyfus_level / instruction_level / environment_level  what was run
--      perspective                    offensive | defensive | investigative
--      framing_source                 chosen (by the player) | assigned (by an instructor)
--      framing_assigned_by            the instructor, when assigned
--      framing                        the full resolved snapshot (transforms, definitions, versions)
--      framing_hash                   hash of that snapshot
--
-- 2. experience_participants: an instructor may assign a participant's
--    perspective and/or level for an experience. A session started by that
--    participant then runs at the assignment, and records it as assigned.
--
-- 3. anchor_context_requirements: the two free-text columns
--    min_instruction_scaffolding / min_environment_ambiguity are DEPRECATED.
--    A requirement is now just (anchor, skill, dreyfus_level): credit at level L
--    needs a session played at L or higher. This migration only relaxes NOT NULL
--    so the new code can insert rows without them. They are DROPPED in a later
--    migration, after the new code is deployed, so a running backend never
--    selects a column that no longer exists.
--
-- Additive. Apply BEFORE restarting a backend that includes the matching code:
-- the session insert, the models and the evaluator use the new columns.

ALTER TABLE forgerange.experience_sessions
    ADD COLUMN perspective          text,
    ADD COLUMN framing_source       text,
    ADD COLUMN framing_assigned_by  uuid,
    ADD COLUMN dreyfus_level        text,
    ADD COLUMN instruction_level    smallint,
    ADD COLUMN environment_level    smallint,
    ADD COLUMN framing              jsonb,
    ADD COLUMN framing_hash         text;

ALTER TABLE forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_framing_source_check
        CHECK (framing_source IS NULL OR framing_source = ANY (ARRAY['chosen'::text, 'assigned'::text])),
    ADD CONSTRAINT experience_sessions_dreyfus_level_check
        CHECK (dreyfus_level IS NULL OR dreyfus_level = ANY (ARRAY[
            'novice'::text, 'advanced_beginner'::text, 'competent'::text,
            'proficient'::text, 'expert'::text])),
    ADD CONSTRAINT experience_sessions_framing_levels_check
        CHECK ((instruction_level IS NULL OR instruction_level BETWEEN 1 AND 5)
           AND (environment_level IS NULL OR environment_level BETWEEN 1 AND 5)),
    -- All of the framing or none of it.
    ADD CONSTRAINT experience_sessions_framing_complete_check
        CHECK (
            (dreyfus_level IS NULL AND instruction_level IS NULL AND environment_level IS NULL
             AND perspective IS NULL AND framing_source IS NULL AND framing IS NULL
             AND framing_hash IS NULL)
            OR
            (dreyfus_level IS NOT NULL AND instruction_level IS NOT NULL AND environment_level IS NOT NULL
             AND perspective IS NOT NULL AND framing_source IS NOT NULL AND framing IS NOT NULL
             AND framing_hash IS NOT NULL)),
    ADD CONSTRAINT experience_sessions_framing_assigned_by_fkey
        FOREIGN KEY (framing_assigned_by) REFERENCES forgerange.users(id) ON DELETE SET NULL;

-- The recorded framing never changes. (framing_assigned_by is excluded so that
-- deleting the instructor's user can still null it via the foreign key.)
CREATE FUNCTION forgerange.experience_sessions_framing_immutable() RETURNS trigger
    LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.dreyfus_level, NEW.instruction_level, NEW.environment_level, NEW.perspective,
        NEW.framing_source, NEW.framing, NEW.framing_hash)
       IS DISTINCT FROM
       (OLD.dreyfus_level, OLD.instruction_level, OLD.environment_level, OLD.perspective,
        OLD.framing_source, OLD.framing, OLD.framing_hash)
    THEN
        RAISE EXCEPTION 'experience_sessions framing is immutable once recorded (session %)', OLD.id;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER experience_sessions_framing_immutable
    BEFORE UPDATE ON forgerange.experience_sessions
    FOR EACH ROW EXECUTE FUNCTION forgerange.experience_sessions_framing_immutable();

ALTER TABLE forgerange.experience_participants
    ADD COLUMN assigned_perspective text,
    ADD COLUMN assigned_level       text,
    ADD COLUMN assigned_by          uuid,
    ADD COLUMN assigned_at          timestamp with time zone;

ALTER TABLE forgerange.experience_participants
    ADD CONSTRAINT experience_participants_assigned_level_check
        CHECK (assigned_level IS NULL OR assigned_level = ANY (ARRAY[
            'novice'::text, 'advanced_beginner'::text, 'competent'::text,
            'proficient'::text, 'expert'::text])),
    ADD CONSTRAINT experience_participants_assigned_by_fkey
        FOREIGN KEY (assigned_by) REFERENCES forgerange.users(id) ON DELETE SET NULL;

ALTER TABLE forgerange.anchor_context_requirements
    ALTER COLUMN min_instruction_scaffolding DROP NOT NULL,
    ALTER COLUMN min_environment_ambiguity   DROP NOT NULL;
