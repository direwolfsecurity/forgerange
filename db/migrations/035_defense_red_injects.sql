-- 035_defense_red_injects.sql
--
-- Defense events, part 2: the rest of a CCDC-style score.
--
-- event_defense gains:
--   grey_snapshot / start_report: what Start did on the range (the greyctl
--     snapshot of the fake internet, and one line per team server snapshot).
--   score_by_name, team_domains, hostnames: check services by DNS name
--     (www.<team domain>) instead of by address, which tests the whole chain.
--     team_domains = {"<team uuid>": "kestrel.lab"}; hostnames = {"website": "www"}.
--   red_points: points a red hit takes off by default; ir_points: the most an
--     incident report can earn by default.
--
-- event_red_findings: what red did to a team (from the Caldera red ledger or
--   typed in by the white cell). status counted | dismissed. key = the
--   ledger row's identity, so importing the same ledger twice adds nothing.
-- event_injects / event_inject_answers: business tasks for the teams, with
--   the white cell's score for each team's answer.
-- event_incident_reports: a team's report of an attack it found, scored by
--   the white cell and optionally matched to a red finding.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.event_defense
    ADD COLUMN grey_snapshot text,
    ADD COLUMN start_report jsonb DEFAULT '[]'::jsonb NOT NULL,
    ADD COLUMN score_by_name boolean DEFAULT false NOT NULL,
    ADD COLUMN team_domains jsonb DEFAULT '{}'::jsonb NOT NULL,
    ADD COLUMN hostnames jsonb DEFAULT '{}'::jsonb NOT NULL,
    ADD COLUMN red_points numeric(8,2) DEFAULT 25 NOT NULL,
    ADD COLUMN ir_points numeric(8,2) DEFAULT 50 NOT NULL;

CREATE TABLE forgerange.event_red_findings (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    team_name text DEFAULT '' NOT NULL,
    happened_at timestamp with time zone NOT NULL,
    tactic text DEFAULT '' NOT NULL,
    technique_id text DEFAULT '' NOT NULL,
    technique_name text DEFAULT '' NOT NULL,
    target text DEFAULT '' NOT NULL,
    ability text DEFAULT '' NOT NULL,
    operation text DEFAULT '' NOT NULL,
    source text DEFAULT 'caldera' NOT NULL,
    status text DEFAULT 'counted' NOT NULL,
    points numeric(8,2) DEFAULT 0 NOT NULL,
    note text DEFAULT '' NOT NULL,
    key text NOT NULL,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_red_findings_status_check CHECK (status IN ('counted', 'dismissed')),
    CONSTRAINT event_red_findings_source_check CHECK (source IN ('caldera', 'white')),
    CONSTRAINT event_red_findings_key_unique UNIQUE (event_id, key)
);
CREATE INDEX event_red_findings_team ON forgerange.event_red_findings (event_id, team_id);

CREATE TABLE forgerange.event_injects (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    title text NOT NULL,
    body text DEFAULT '' NOT NULL,
    points numeric(8,2) DEFAULT 25 NOT NULL,
    due_minutes integer,
    released_at timestamp with time zone,
    due_at timestamp with time zone,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_injects_title_check CHECK (char_length(title) BETWEEN 1 AND 200)
);

CREATE TABLE forgerange.event_inject_answers (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    inject_id uuid NOT NULL REFERENCES forgerange.event_injects(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    answer text DEFAULT '' NOT NULL,
    submitted_by uuid,
    submitted_at timestamp with time zone DEFAULT now() NOT NULL,
    score numeric(8,2),
    feedback text DEFAULT '' NOT NULL,
    scored_at timestamp with time zone,
    CONSTRAINT event_inject_answers_unique UNIQUE (inject_id, team_id)
);

CREATE TABLE forgerange.event_incident_reports (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid NOT NULL REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    title text NOT NULL,
    detected_at timestamp with time zone,
    target text DEFAULT '' NOT NULL,
    technique_id text DEFAULT '' NOT NULL,
    summary text DEFAULT '' NOT NULL,
    actions text DEFAULT '' NOT NULL,
    submitted_by uuid,
    submitted_at timestamp with time zone DEFAULT now() NOT NULL,
    score numeric(8,2),
    feedback text DEFAULT '' NOT NULL,
    finding_id uuid REFERENCES forgerange.event_red_findings(id) ON DELETE SET NULL,
    scored_at timestamp with time zone,
    CONSTRAINT event_incident_reports_title_check CHECK (char_length(title) BETWEEN 1 AND 200)
);
CREATE INDEX event_incident_reports_team ON forgerange.event_incident_reports (event_id, team_id);
