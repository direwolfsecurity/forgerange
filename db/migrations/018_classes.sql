-- 018_classes.sql
--
-- Classes: a layer between the school (organization) and its teams and
-- players: school -> class -> team -> player.
--
-- - forgerange.classes: name plus start and end dates. The dates are for
--   reports and for showing current vs past classes; they never lock anyone
--   out.
-- - forgerange.class_members: who is in a class, as a student or as one of
--   its instructors. A student may be in several classes at once.
-- - forgerange.teams.class_id: a team belongs to at most one class.
--
-- A class is managed by a super admin or by the instructor(s) assigned to it.
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.classes (
    id          uuid DEFAULT gen_random_uuid() NOT NULL,
    org_id      uuid NOT NULL,
    name        text NOT NULL,
    start_date  date,
    end_date    date,
    notes       text DEFAULT ''::text NOT NULL,
    created_at  timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT classes_pkey PRIMARY KEY (id),
    CONSTRAINT classes_org_id_fkey FOREIGN KEY (org_id)
        REFERENCES forgerange.organizations(id) ON DELETE CASCADE,
    CONSTRAINT classes_org_name_key UNIQUE (org_id, name),
    CONSTRAINT classes_dates_check
        CHECK (start_date IS NULL OR end_date IS NULL OR end_date >= start_date)
);

CREATE TABLE forgerange.class_members (
    class_id  uuid NOT NULL,
    user_id   uuid NOT NULL,
    role      text NOT NULL,
    added_at  timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT class_members_pkey PRIMARY KEY (class_id, user_id),
    CONSTRAINT class_members_class_id_fkey FOREIGN KEY (class_id)
        REFERENCES forgerange.classes(id) ON DELETE CASCADE,
    CONSTRAINT class_members_user_id_fkey FOREIGN KEY (user_id)
        REFERENCES forgerange.users(id) ON DELETE CASCADE,
    CONSTRAINT class_members_role_check CHECK (role IN ('student', 'instructor'))
);

CREATE INDEX class_members_user_id_idx ON forgerange.class_members (user_id);

ALTER TABLE forgerange.teams
    ADD COLUMN class_id uuid,
    ADD CONSTRAINT teams_class_id_fkey FOREIGN KEY (class_id)
        REFERENCES forgerange.classes(id) ON DELETE SET NULL;

CREATE INDEX teams_class_id_idx ON forgerange.teams (class_id);
