-- 037_event_final_results.sql
--
-- Freeze at End (Tim 2026-12-18): when a defense event ends, its final
-- scores, sides and team members are copied here, so later changes to
-- rosters, teams or settings never rewrite old results. Event history
-- (Class > Progress) reads only these tables.
--
-- event_defense.frozen_at: when the copy was made (null = not frozen yet).
--
-- event_final_teams: one row per team in the event, with its place, its
--   side and every part of its score as they stood at End. team_name is
--   copied because a team can be renamed or deleted later; team_id has no
--   foreign key for the same reason.
--
-- event_final_members: who was on each team at End (username copied too).
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.event_defense
    ADD COLUMN frozen_at timestamptz;

CREATE TABLE forgerange.event_final_teams (
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid NOT NULL,
    team_name text NOT NULL,
    side text NOT NULL,
    rank integer NOT NULL,
    teams_in_event integer NOT NULL,
    total numeric(10,2) NOT NULL,
    service_points numeric(10,2) NOT NULL,
    possible numeric(10,2) NOT NULL,
    injects numeric(10,2) NOT NULL,
    incidents numeric(10,2) NOT NULL,
    red numeric(10,2) NOT NULL,
    red_earned numeric(10,2) NOT NULL,
    adjustments numeric(10,2) NOT NULL,
    rounds integer NOT NULL,
    frozen_at timestamptz DEFAULT now() NOT NULL,
    PRIMARY KEY (event_id, team_id)
);

CREATE TABLE forgerange.event_final_members (
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid NOT NULL,
    user_id uuid NOT NULL,
    username text NOT NULL,
    PRIMARY KEY (event_id, team_id, user_id)
);

CREATE INDEX event_final_members_user_idx ON forgerange.event_final_members (user_id);
