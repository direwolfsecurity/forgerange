-- 019_framework_catalogs.sql
--
-- MITRE catalogs, loaded and kept up to date with the Sync button on
-- Admin -> Frameworks.
--
-- - forgerange.frameworks gets one row per catalog (key = the prefix used in
--   learning packs: attack, d3fend, car, engage, atlas, capec, cwe).
-- - forgerange.framework_items: every technique, tactic, mitigation,
--   detection, weakness ... of a catalog, by MITRE's own ID. Items are never
--   deleted: one that leaves the catalog keeps its row with in_latest = false,
--   so content mapped to it does not break.
-- - forgerange.framework_links: how items relate (sub-technique of, in
--   tactic, mitigates, detects, uses = procedure examples, maps to another
--   catalog). to_ref is "<framework key>:<external id>", so a link can point
--   into a catalog that is not loaded yet. Rebuilt on every sync.
-- - forgerange.framework_syncs: every check and apply, who and when.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.framework_items (
    id                  uuid DEFAULT gen_random_uuid() NOT NULL,
    framework_id        uuid NOT NULL,
    external_id         text NOT NULL,
    kind                text NOT NULL,
    name                text NOT NULL,
    description         text DEFAULT ''::text NOT NULL,
    url                 text,
    parent_external_id  text,
    platforms           text[] DEFAULT '{}'::text[] NOT NULL,
    domains             text[] DEFAULT '{}'::text[] NOT NULL,
    deprecated          boolean DEFAULT false NOT NULL,
    revoked             boolean DEFAULT false NOT NULL,
    in_latest           boolean DEFAULT true NOT NULL,
    extra               jsonb DEFAULT '{}'::jsonb NOT NULL,
    fingerprint         text NOT NULL,
    first_version       text,
    last_version        text,
    updated_at          timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT framework_items_pkey PRIMARY KEY (id),
    CONSTRAINT framework_items_framework_external_key UNIQUE (framework_id, external_id),
    CONSTRAINT framework_items_framework_id_fkey FOREIGN KEY (framework_id)
        REFERENCES forgerange.frameworks(id) ON DELETE CASCADE
);

CREATE INDEX ix_framework_items_kind ON forgerange.framework_items USING btree (framework_id, kind);
CREATE INDEX ix_framework_items_external_id ON forgerange.framework_items USING btree (external_id);

CREATE TABLE forgerange.framework_links (
    framework_id      uuid NOT NULL,
    from_external_id  text NOT NULL,
    kind              text NOT NULL,
    to_ref            text NOT NULL,
    note              text DEFAULT ''::text NOT NULL,
    CONSTRAINT framework_links_pkey PRIMARY KEY (framework_id, from_external_id, kind, to_ref),
    CONSTRAINT framework_links_framework_id_fkey FOREIGN KEY (framework_id)
        REFERENCES forgerange.frameworks(id) ON DELETE CASCADE
);

CREATE INDEX ix_framework_links_to_ref ON forgerange.framework_links USING btree (to_ref);

CREATE TABLE forgerange.framework_syncs (
    id             uuid DEFAULT gen_random_uuid() NOT NULL,
    framework_id   uuid NOT NULL,
    user_id        uuid,
    source         text NOT NULL,
    source_detail  text DEFAULT ''::text NOT NULL,
    version        text,
    status         text NOT NULL,
    summary        jsonb DEFAULT '{}'::jsonb NOT NULL,
    error          text,
    created_at     timestamp with time zone DEFAULT now() NOT NULL,
    applied_at     timestamp with time zone,
    CONSTRAINT framework_syncs_pkey PRIMARY KEY (id),
    CONSTRAINT framework_syncs_source_check CHECK (source = ANY (ARRAY['online'::text, 'upload'::text])),
    CONSTRAINT framework_syncs_status_check CHECK (status = ANY (ARRAY['checked'::text, 'applied'::text, 'failed'::text, 'replaced'::text])),
    CONSTRAINT framework_syncs_framework_id_fkey FOREIGN KEY (framework_id)
        REFERENCES forgerange.frameworks(id) ON DELETE CASCADE,
    CONSTRAINT framework_syncs_user_id_fkey FOREIGN KEY (user_id)
        REFERENCES forgerange.users(id) ON DELETE SET NULL
);

CREATE INDEX ix_framework_syncs_framework ON forgerange.framework_syncs USING btree (framework_id, created_at DESC);

INSERT INTO forgerange.frameworks (key, name, type, source_uri, description) VALUES
    ('attack', 'MITRE ATT&CK', 'mitre', 'https://attack.mitre.org/',
     'Adversary tactics and techniques (Enterprise, Mobile, ICS), with mitigations, detections and procedure examples.'),
    ('d3fend', 'MITRE D3FEND', 'mitre', 'https://d3fend.mitre.org/',
     'Defensive techniques.'),
    ('car', 'MITRE CAR', 'mitre', 'https://car.mitre.org/',
     'Cyber Analytics Repository: detection analytics mapped to ATT&CK.'),
    ('engage', 'MITRE Engage', 'mitre', 'https://engage.mitre.org/',
     'Adversary engagement: denial, deception and engagement activities.'),
    ('atlas', 'MITRE ATLAS', 'mitre', 'https://atlas.mitre.org/',
     'Adversary tactics and techniques against AI systems.'),
    ('capec', 'MITRE CAPEC', 'mitre', 'https://capec.mitre.org/',
     'Common Attack Pattern Enumeration and Classification.'),
    ('cwe', 'MITRE CWE', 'mitre', 'https://cwe.mitre.org/',
     'Common Weakness Enumeration.')
ON CONFLICT (key) DO NOTHING;
