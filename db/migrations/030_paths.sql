-- 030_paths.sql
--
-- Paths: an ordered set of steps with a story, one layer above content packs
-- (learn repo, paths/<id>/path.json and its Markdown). A path holds
-- references, not activities: each step points at Learn packs and Practice
-- labs by pack key, and has a Markdown guide. The first path is the company
-- ladder (Build mode).
--
-- path_signoffs: a teacher marks a step passed for a team (or a student, for
-- a path whose unit is student). Until the service checker exists, this is
-- how a Build tier is marked done.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.content_paths (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    path_key text NOT NULL UNIQUE,
    title text NOT NULL,
    summary text DEFAULT ''::text NOT NULL,
    version text NOT NULL,
    unit text DEFAULT 'team'::text NOT NULL,
    intro_doc text,
    steps jsonb DEFAULT '[]'::jsonb NOT NULL,
    guides jsonb DEFAULT '[]'::jsonb NOT NULL,
    docs jsonb DEFAULT '{}'::jsonb NOT NULL,
    authors text[] DEFAULT '{}'::text[] NOT NULL,
    publisher text DEFAULT ''::text NOT NULL,
    license text DEFAULT ''::text NOT NULL,
    released date,
    changes jsonb DEFAULT '[]'::jsonb NOT NULL,
    source text NOT NULL,
    source_ref text DEFAULT ''::text NOT NULL,
    active boolean DEFAULT true NOT NULL,
    loaded_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    loaded_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT content_paths_unit_check CHECK (unit = ANY (ARRAY['team'::text, 'student'::text]))
);

CREATE TABLE forgerange.path_signoffs (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    path_id uuid NOT NULL REFERENCES forgerange.content_paths(id) ON DELETE CASCADE,
    step_id text NOT NULL,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    user_id uuid REFERENCES forgerange.users(id) ON DELETE CASCADE,
    note text DEFAULT ''::text NOT NULL,
    signed_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    signed_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT path_signoffs_one_owner CHECK ((team_id IS NULL) <> (user_id IS NULL))
);

CREATE UNIQUE INDEX path_signoffs_team_step ON forgerange.path_signoffs (path_id, step_id, team_id)
    WHERE team_id IS NOT NULL;
CREATE UNIQUE INDEX path_signoffs_user_step ON forgerange.path_signoffs (path_id, step_id, user_id)
    WHERE user_id IS NOT NULL;
