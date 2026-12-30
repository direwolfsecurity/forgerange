-- 047_blue_questions.sql
--
-- Questions blue teams answer about their own network (Tim 2026-12-30), so
-- they learn their environment and read the documentation. They are objectives
-- of kind 'blue': full value for every team, three tries each, nobody loses.
--
-- event_objectives gains
--   team_answers: {team id: [right answers]} for a question whose answer
--     differs per team. A team that isn't in it is checked against `answers`.
--   answers_at: when the right answers last changed. Only wrong tries after it
--     count, so a corrected answer gives every team its tries back.
-- event_final_teams gains questions: what a blue team earned with them.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.event_objectives
    ADD COLUMN team_answers jsonb DEFAULT '{}'::jsonb NOT NULL,
    ADD COLUMN answers_at timestamp with time zone,
    DROP CONSTRAINT event_objectives_kind_check,
    ADD CONSTRAINT event_objectives_kind_check CHECK (kind IN ('flag', 'fixed', 'blue')),
    ADD CONSTRAINT event_objectives_team_answers_check CHECK (jsonb_typeof(team_answers) = 'object'),
    -- It is every blue team's question, never on one team's box.
    ADD CONSTRAINT event_objectives_blue_check CHECK (kind <> 'blue' OR team_id IS NULL);

ALTER TABLE forgerange.event_final_teams
    ADD COLUMN questions numeric(10,2) DEFAULT 0 NOT NULL;
