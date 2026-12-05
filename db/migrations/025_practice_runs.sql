-- 025_practice_runs.sql
--
-- Practice labs, step 2: running a lab on a practice Proxmox server.
--
-- 1. proxmox_nodes gets practice settings. A node with practice_labs = true
--    is one of the practice servers (range assets/white/practice-proxmox):
--    its bridges vmbr<first> .. vmbr<first+count-1> have no uplink, and
--    every lab VM goes in its pool. practice_max_labs caps labs running at
--    once, practice_max_starting caps labs booting at once (slow disks).
-- 2. practice_runs: one student's lab, from Play to destroyed. A student has
--    at most one run that is not over; a bridge holds at most one run.
--    The flags column holds the run's own flag values: it is never sent to
--    a browser.
-- 3. learning_statements: what happened, shaped like xAPI (actor = handle
--    through user_id, verb, object, result). An outbox: sent_at is filled
--    when a sender (later) has passed it to the school's LRS.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.proxmox_nodes
    ADD COLUMN practice_labs boolean NOT NULL DEFAULT false,
    ADD COLUMN practice_pool text NOT NULL DEFAULT 'practice',
    ADD COLUMN practice_bridge_first integer NOT NULL DEFAULT 1001,
    ADD COLUMN practice_bridge_count integer NOT NULL DEFAULT 20,
    ADD COLUMN practice_max_labs integer NOT NULL DEFAULT 7,
    ADD COLUMN practice_max_starting integer NOT NULL DEFAULT 2;

ALTER TABLE forgerange.proxmox_nodes
    ADD CONSTRAINT proxmox_nodes_practice_pool_check
        CHECK (practice_pool ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$'),
    ADD CONSTRAINT proxmox_nodes_practice_bridges_check
        CHECK (practice_bridge_first BETWEEN 1 AND 9999
               AND practice_bridge_count BETWEEN 1 AND 99
               AND practice_bridge_first + practice_bridge_count <= 10000),
    ADD CONSTRAINT proxmox_nodes_practice_limits_check
        CHECK (practice_max_labs BETWEEN 0 AND 99 AND practice_max_starting BETWEEN 1 AND 20);

CREATE TABLE forgerange.practice_runs (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES forgerange.users(id) ON DELETE CASCADE,
    content_pack_id uuid REFERENCES forgerange.content_packs(id) ON DELETE SET NULL,
    -- Copied from the pack, so a run still makes sense after the pack changes or goes.
    pack_key text NOT NULL,
    pack_version text NOT NULL,
    title text NOT NULL,
    level integer NOT NULL CHECK (level BETWEEN 1 AND 5),
    state text NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued', 'starting', 'running', 'stopping', 'stopped', 'error')),
    -- What the worker builds: machines and setup, copied at Play.
    plan jsonb NOT NULL,
    flags jsonb NOT NULL DEFAULT '{}'::jsonb,
    node_id uuid REFERENCES forgerange.proxmox_nodes(id) ON DELETE SET NULL,
    bridge text,
    vmids jsonb NOT NULL DEFAULT '{}'::jsonb,
    progress text NOT NULL DEFAULT '',
    error text,
    minutes integer NOT NULL DEFAULT 60 CHECK (minutes BETWEEN 5 AND 240),
    extended boolean NOT NULL DEFAULT false,
    stop_reason text CHECK (stop_reason IN ('student', 'timeout', 'failed', 'admin', 'worker')),
    answers jsonb NOT NULL DEFAULT '{}'::jsonb,
    score integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    claimed_at timestamptz,
    ready_at timestamptz,
    expires_at timestamptz,
    stopped_at timestamptz,
    CHECK (bridge IS NULL OR bridge ~ '^vmbr[0-9]{1,4}$')
);

-- One lab at a time per student.
CREATE UNIQUE INDEX practice_runs_one_active_per_user
    ON forgerange.practice_runs (user_id)
    WHERE state IN ('queued', 'starting', 'running', 'stopping');

-- One lab per bridge: a bridge is free again only once its VMs are gone.
CREATE UNIQUE INDEX practice_runs_one_per_bridge
    ON forgerange.practice_runs (node_id, bridge)
    WHERE state IN ('starting', 'running', 'stopping');

CREATE INDEX practice_runs_state ON forgerange.practice_runs (state, created_at);
CREATE INDEX practice_runs_user ON forgerange.practice_runs (user_id, created_at DESC);

CREATE TABLE forgerange.learning_statements (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES forgerange.users(id) ON DELETE CASCADE,
    -- xAPI verb id, for example http://adlnet.gov/expapi/verbs/launched
    verb text NOT NULL,
    -- What it was done to: a lab ("lab:pop-the-box"), a question, a card.
    object_id text NOT NULL,
    object_name text NOT NULL DEFAULT '',
    result jsonb,
    context jsonb NOT NULL DEFAULT '{}'::jsonb,
    practice_run_id uuid REFERENCES forgerange.practice_runs(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz
);

CREATE INDEX learning_statements_unsent ON forgerange.learning_statements (created_at) WHERE sent_at IS NULL;
CREATE INDEX learning_statements_user ON forgerange.learning_statements (user_id, created_at);
