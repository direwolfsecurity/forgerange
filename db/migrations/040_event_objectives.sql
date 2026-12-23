-- 040_event_objectives.sql
--
-- Event objectives (Tim 2026-12-23): things a player proves by typing an
-- answer during a defense event. A flag file is one kind ('flag', its value
-- can rotate); a question about a target with a fixed answer is another
-- ('fixed', never rotates). Both are scored and logged the same way.
--
-- event_objectives: the list. team_id = the blue team that owns the box; null
--   means nobody's box (red earns, no blue team loses).
-- event_objective_flags: every value a flag objective has had. good_until
--   null = the current one; an older one stays good until that time.
-- event_submissions: every answer typed, right or wrong. The clues for who is
--   sharing with whom are in here.
--
-- event_defense gains the scoring rules:
--   tier_percents: what the 1st, 2nd, 3rd... team to capture gets, in percent.
--   tier_after_percent: what every later team gets (0 = logged, no points).
--   capture_by: a 'team' captures once, or each 'player' does.
--   repeat_pays: true = the same objective pays again after each new flag.
--   who_submits: only 'red' teams, or 'any' team but the owner.
--   red_cap_percent: most a blue team can lose to red in one round, as a
--     percent of the service points it could earn that round. null = no limit.
--   floor_at_zero: a blue team's total never goes below zero.
--   paused_at: when the current pause began, so old flags don't run out in it.
--
-- event_red_findings gains 'capture' as a source, objective_id, and
--   blue_points: what blue loses when it is not what red earned.
--
-- Events that already started keep the scores they had: no cap and no floor.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.event_defense
    ADD COLUMN tier_percents jsonb DEFAULT '[100, 75, 50]'::jsonb NOT NULL,
    ADD COLUMN tier_after_percent numeric(5,2) DEFAULT 0 NOT NULL,
    ADD COLUMN capture_by text DEFAULT 'team' NOT NULL,
    ADD COLUMN repeat_pays boolean DEFAULT false NOT NULL,
    ADD COLUMN who_submits text DEFAULT 'red' NOT NULL,
    ADD COLUMN red_cap_percent numeric(6,2) DEFAULT 50,
    ADD COLUMN floor_at_zero boolean DEFAULT true NOT NULL,
    ADD COLUMN paused_at timestamp with time zone,
    ADD CONSTRAINT event_defense_capture_by_check CHECK (capture_by IN ('team', 'player')),
    ADD CONSTRAINT event_defense_who_submits_check CHECK (who_submits IN ('red', 'any')),
    ADD CONSTRAINT event_defense_tiers_check CHECK (jsonb_typeof(tier_percents) = 'array');

UPDATE forgerange.event_defense SET red_cap_percent = NULL, floor_at_zero = false WHERE state <> 'setup';

CREATE TABLE forgerange.event_objectives (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    kind text NOT NULL,
    question text NOT NULL,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    box text DEFAULT '' NOT NULL,
    points numeric(8,2) NOT NULL,
    answers jsonb DEFAULT '[]'::jsonb NOT NULL,
    shown boolean DEFAULT false NOT NULL,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_objectives_kind_check CHECK (kind IN ('flag', 'fixed')),
    CONSTRAINT event_objectives_points_check CHECK (points >= 0),
    CONSTRAINT event_objectives_answers_check CHECK (
        jsonb_typeof(answers) = 'array' AND (kind <> 'fixed' OR jsonb_array_length(answers) > 0))
);
CREATE INDEX event_objectives_event ON forgerange.event_objectives (event_id);

CREATE TABLE forgerange.event_objective_flags (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    objective_id uuid NOT NULL REFERENCES forgerange.event_objectives(id) ON DELETE CASCADE,
    value text NOT NULL,
    made_at timestamp with time zone DEFAULT now() NOT NULL,
    good_until timestamp with time zone,
    CONSTRAINT event_objective_flags_value_unique UNIQUE (value)
);
-- One current flag per objective.
CREATE UNIQUE INDEX event_objective_flags_current
    ON forgerange.event_objective_flags (objective_id) WHERE good_until IS NULL;

CREATE TABLE forgerange.event_submissions (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    at timestamp with time zone DEFAULT now() NOT NULL,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    team_name text NOT NULL,
    user_id uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    username text NOT NULL,
    address text DEFAULT '' NOT NULL,
    typed text NOT NULL,
    outcome text NOT NULL,
    objective_id uuid REFERENCES forgerange.event_objectives(id) ON DELETE SET NULL,
    flag_id uuid REFERENCES forgerange.event_objective_flags(id) ON DELETE SET NULL,
    place integer,
    points numeric(8,2) DEFAULT 0 NOT NULL,
    CONSTRAINT event_submissions_outcome_check CHECK (
        outcome IN ('captured', 'logged', 'again', 'expired', 'own', 'wrong'))
);
CREATE INDEX event_submissions_event ON forgerange.event_submissions (event_id, at);
CREATE INDEX event_submissions_objective ON forgerange.event_submissions (objective_id, outcome);

ALTER TABLE forgerange.event_red_findings
    ADD COLUMN objective_id uuid REFERENCES forgerange.event_objectives(id) ON DELETE SET NULL,
    ADD COLUMN blue_points numeric(8,2);

ALTER TABLE forgerange.event_red_findings
    DROP CONSTRAINT event_red_findings_source_check,
    ADD CONSTRAINT event_red_findings_source_check
        CHECK (source IN ('caldera', 'white', 'beacon', 'claim', 'capture'));
