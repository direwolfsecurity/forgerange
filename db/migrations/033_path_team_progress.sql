-- 033_path_team_progress.sql
--
-- Team progress on a path (the company ladder), beside the sign-offs (030).
--
-- path_team_state: one row per team per path. The teacher sets the team's
-- company network (seat: 105 means 192.168.105.0/24, used to fill the
-- team's own addresses into the guides) and the step it is working on.
--
-- path_task_ticks: a build task inside a step (S1, N2, B1...) that the team
-- marked done. Teachers still sign the whole step off (path_signoffs).
--
-- 032 is taken by the self-registration work. Additive. Apply BEFORE
-- restarting a backend that includes it.

CREATE TABLE forgerange.path_team_state (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    path_id uuid NOT NULL REFERENCES forgerange.content_paths(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    seat integer,
    current_step text,
    updated_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT path_team_state_seat_check CHECK (seat IS NULL OR (seat >= 1 AND seat <= 254)),
    CONSTRAINT path_team_state_one UNIQUE (path_id, team_id)
);

CREATE TABLE forgerange.path_task_ticks (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    path_id uuid NOT NULL REFERENCES forgerange.content_paths(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    step_id text NOT NULL,
    task_id text NOT NULL,
    done_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    done_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT path_task_ticks_one UNIQUE (path_id, team_id, step_id, task_id)
);
