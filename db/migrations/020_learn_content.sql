-- 020_learn_content.sql
--
-- Learn: browser activities (flash cards first) from the learn repo
-- (github.com/direwolfsecurity/learn), loaded server-wide by a teacher in
-- the Content library.
--
-- - forgerange.content_packs: one row per pack id. Loading a newer version
--   replaces its cards in place; unloading only hides it (active = false),
--   so students' progress stays.
-- - forgerange.content_pack_frameworks: which framework items a pack or
--   card teaches ("attack:T1046"), for reports.
-- - forgerange.learn_attempts: every try. Students may redo a pack as often
--   as they like; best, latest and number of tries come from here.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.content_packs (
    id            uuid DEFAULT gen_random_uuid() NOT NULL,
    pack_key      text NOT NULL,
    type          text NOT NULL,
    title         text NOT NULL,
    summary       text DEFAULT ''::text NOT NULL,
    version       text NOT NULL,
    level         text NOT NULL,
    minutes       integer NOT NULL,
    language      text DEFAULT 'en'::text NOT NULL,
    frameworks    text[] DEFAULT '{}'::text[] NOT NULL,
    tags          text[] DEFAULT '{}'::text[] NOT NULL,
    authors       text[] DEFAULT '{}'::text[] NOT NULL,
    items         jsonb DEFAULT '[]'::jsonb NOT NULL,
    item_count    integer DEFAULT 0 NOT NULL,
    source        text NOT NULL,
    source_ref    text DEFAULT ''::text NOT NULL,
    active        boolean DEFAULT true NOT NULL,
    loaded_by     uuid,
    loaded_at     timestamp with time zone DEFAULT now() NOT NULL,
    created_at    timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT content_packs_pkey PRIMARY KEY (id),
    CONSTRAINT content_packs_pack_key_key UNIQUE (pack_key),
    CONSTRAINT content_packs_type_check CHECK (type = ANY (ARRAY['flashcards'::text])),
    CONSTRAINT content_packs_source_check CHECK (source = ANY (ARRAY['github'::text, 'upload'::text])),
    CONSTRAINT content_packs_loaded_by_fkey FOREIGN KEY (loaded_by)
        REFERENCES forgerange.users(id) ON DELETE SET NULL
);

CREATE TABLE forgerange.content_pack_frameworks (
    content_pack_id  uuid NOT NULL,
    ref              text NOT NULL,
    card_id          text DEFAULT ''::text NOT NULL,
    CONSTRAINT content_pack_frameworks_pkey PRIMARY KEY (content_pack_id, ref, card_id),
    CONSTRAINT content_pack_frameworks_pack_fkey FOREIGN KEY (content_pack_id)
        REFERENCES forgerange.content_packs(id) ON DELETE CASCADE
);

CREATE INDEX ix_content_pack_frameworks_ref ON forgerange.content_pack_frameworks USING btree (ref);

CREATE TABLE forgerange.learn_attempts (
    id               uuid DEFAULT gen_random_uuid() NOT NULL,
    content_pack_id  uuid NOT NULL,
    user_id          uuid NOT NULL,
    pack_version     text NOT NULL,
    answers          jsonb DEFAULT '{}'::jsonb NOT NULL,
    total            integer NOT NULL,
    seen             integer DEFAULT 0 NOT NULL,
    known            integer DEFAULT 0 NOT NULL,
    score            integer DEFAULT 0 NOT NULL,
    done             boolean DEFAULT false NOT NULL,
    started_at       timestamp with time zone DEFAULT now() NOT NULL,
    updated_at       timestamp with time zone DEFAULT now() NOT NULL,
    finished_at      timestamp with time zone,
    CONSTRAINT learn_attempts_pkey PRIMARY KEY (id),
    CONSTRAINT learn_attempts_score_check CHECK (score >= 0 AND score <= 100),
    CONSTRAINT learn_attempts_pack_fkey FOREIGN KEY (content_pack_id)
        REFERENCES forgerange.content_packs(id) ON DELETE CASCADE,
    CONSTRAINT learn_attempts_user_fkey FOREIGN KEY (user_id)
        REFERENCES forgerange.users(id) ON DELETE CASCADE
);

CREATE INDEX ix_learn_attempts_user ON forgerange.learn_attempts USING btree (user_id, content_pack_id);
CREATE INDEX ix_learn_attempts_pack ON forgerange.learn_attempts USING btree (content_pack_id);
