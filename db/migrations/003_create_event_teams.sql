-- 003_create_event_teams.sql
--
-- Event <-> Team enrollment (many-to-many). Teams are standing org entities that
-- compete in many events; this join makes them first-class event members.
-- ON DELETE CASCADE on both FKs: removing an event or a team removes its
-- enrollment rows (the enrollment has no meaning without both ends).
-- seed / bracket_position are nullable placeholders for future bracketed play.

CREATE TABLE forgerange.event_teams (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'enrolled',
    seed integer,
    bracket_position integer,
    joined_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT event_teams_event_team_key UNIQUE (event_id, team_id),
    CONSTRAINT event_teams_status_check CHECK (status = ANY (ARRAY['enrolled'::text, 'withdrawn'::text]))
);
