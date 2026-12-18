-- 036_defense_red_sides.sql
--
-- Defense events, part 3: red teams earn, blue teams defend.
--
-- event_teams.side: 'blue' (defends its company, scored by the checker) or
--   'red' (attacks, scored by what red earns). Default blue, so every team
--   already in an event stays blue.
--
-- event_red_agents: a red player's beacon identity for one event. The token
--   is what the player puts in dw-beacon on a box they have taken; it is also
--   their king-of-the-hill handle. Not a real secret (like the team marker),
--   so it is stored as written and shown on the player's page.
--
-- event_beacon_pings: one row per (agent, box), updated every time dw-beacon
--   calls home. first_seen..last_seen is how long red has owned that box
--   without blue noticing. privilege = 'root' or 'user'.
--
-- event_red_findings gains:
--   red_team_id / red_user_id: who gets the points (blue still loses them).
--   round: the scoring round a beacon finding belongs to (null for others).
--   The status check gains 'pending' (a claim waiting for the white cell);
--   the source check gains 'beacon' and 'claim'.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.event_teams
    ADD COLUMN side text DEFAULT 'blue' NOT NULL,
    ADD CONSTRAINT event_teams_side_check CHECK (side IN ('blue', 'red'));

-- Per-event red scoring numbers, all tunable by the white cell before start.
--   beacon_root_points / beacon_user_points: a live beacon each round, by how
--     it runs on the box. winback_percent: how much of a red hit a correct,
--     signed incident report wins back for blue.
ALTER TABLE forgerange.event_defense
    ADD COLUMN beacon_root_points numeric(8,2) DEFAULT 15 NOT NULL,
    ADD COLUMN beacon_user_points numeric(8,2) DEFAULT 10 NOT NULL,
    ADD COLUMN winback_percent numeric(5,2) DEFAULT 50 NOT NULL;

CREATE TABLE forgerange.event_red_agents (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    red_team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    user_id uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    handle text NOT NULL,
    token text NOT NULL,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_red_agents_token_unique UNIQUE (token),
    CONSTRAINT event_red_agents_handle_check CHECK (char_length(handle) BETWEEN 1 AND 40)
);
CREATE INDEX event_red_agents_team ON forgerange.event_red_agents (event_id, red_team_id);

CREATE TABLE forgerange.event_beacon_pings (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    agent_id uuid NOT NULL REFERENCES forgerange.event_red_agents(id) ON DELETE CASCADE,
    blue_team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    box_host text DEFAULT '' NOT NULL,
    box_address text DEFAULT '' NOT NULL,
    privilege text DEFAULT 'user' NOT NULL,
    first_seen timestamp with time zone DEFAULT now() NOT NULL,
    last_seen timestamp with time zone DEFAULT now() NOT NULL,
    pings integer DEFAULT 1 NOT NULL,
    CONSTRAINT event_beacon_pings_privilege_check CHECK (privilege IN ('root', 'user')),
    CONSTRAINT event_beacon_pings_box_unique UNIQUE (agent_id, box_address)
);
CREATE INDEX event_beacon_pings_blue ON forgerange.event_beacon_pings (event_id, blue_team_id);

ALTER TABLE forgerange.event_red_findings
    ADD COLUMN red_team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    ADD COLUMN red_user_id uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    ADD COLUMN round integer;

ALTER TABLE forgerange.event_red_findings
    DROP CONSTRAINT event_red_findings_status_check,
    ADD CONSTRAINT event_red_findings_status_check CHECK (status IN ('counted', 'dismissed', 'pending'));

ALTER TABLE forgerange.event_red_findings
    DROP CONSTRAINT event_red_findings_source_check,
    ADD CONSTRAINT event_red_findings_source_check CHECK (source IN ('caldera', 'white', 'beacon', 'claim'));
