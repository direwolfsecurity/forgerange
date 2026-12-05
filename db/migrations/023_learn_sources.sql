-- 023_learn_sources.sql
--
-- Learn: more than one place to get packs from. The Content library always
-- offers the server's default learn repo (FORGERANGE_LEARN_REPO, normally
-- direwolfsecurity/learn). An admin can add other public GitHub repos (a
-- teacher's fork, a school's own content) here, from the page, with no
-- restart. Each pack remembers the repo it came from in source_ref
-- ("owner/name@tags/v1.0.0"), and a pack id loaded from one repo can't be
-- replaced from another.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.learn_sources (
    repo text PRIMARY KEY,
    added_by uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    added_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT learn_sources_repo_check CHECK (repo ~ '^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$')
);
