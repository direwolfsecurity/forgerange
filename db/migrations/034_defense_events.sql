-- 034_defense_events.sql
--
-- Defense events (CCDC-style): an event's teams keep their services up while
-- the service checker tries them every round. ForgeRange pulls each scored
-- round from the checker and keeps it for the whole event.
--
-- event_defense: one row per defense event. path_id = the path whose services
-- count (the company ladder). weights = {"website": 10, ...} by check name.
-- first_round = the checker's round number when the event started: only
-- clock rounds after it are scored. public_key = the secret part of the
-- no-login scoreboard link (NULL = no public link). board_visible = the white
-- cell can hide the scoreboard (usually near the end).
--
-- event_round_results: one scored round x team x service.
-- event_adjustments: white cell points with a reason (later also red
-- deductions and injects, by kind).
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.event_defense (
    event_id uuid PRIMARY KEY REFERENCES forgerange.events(id) ON DELETE CASCADE,
    path_id uuid REFERENCES forgerange.content_paths(id) ON DELETE SET NULL,
    round_minutes integer DEFAULT 15 NOT NULL,
    weights jsonb DEFAULT '{}'::jsonb NOT NULL,
    board_visible boolean DEFAULT true NOT NULL,
    public_key text UNIQUE,
    state text DEFAULT 'setup' NOT NULL,
    first_round integer,
    last_round integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone,
    ended_at timestamp with time zone,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_defense_minutes_check CHECK (round_minutes >= 1 AND round_minutes <= 240),
    CONSTRAINT event_defense_state_check CHECK (state = ANY (ARRAY['setup', 'running', 'paused', 'ended']))
);

CREATE TABLE forgerange.event_round_results (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    round integer NOT NULL,
    round_at timestamp with time zone NOT NULL,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    team_name text NOT NULL,
    service text NOT NULL,
    check_name text DEFAULT '' NOT NULL,
    level integer DEFAULT 0 NOT NULL,
    max_level integer DEFAULT 0 NOT NULL,
    weight numeric(8,2) DEFAULT 0 NOT NULL,
    points numeric(10,2) DEFAULT 0 NOT NULL,
    problem text DEFAULT '' NOT NULL,
    CONSTRAINT event_round_results_one UNIQUE (event_id, round, team_name, service)
);

CREATE INDEX event_round_results_event_team ON forgerange.event_round_results (event_id, team_id);

CREATE TABLE forgerange.event_adjustments (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    kind text DEFAULT 'white' NOT NULL,
    points numeric(10,2) NOT NULL,
    reason text NOT NULL,
    created_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_adjustments_reason_check CHECK (length(reason) >= 3)
);
