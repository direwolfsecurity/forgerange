-- 045_flag_helper.sql
--
-- ForgeRange writes and rotates event flags on the teams' own boxes (Tim
-- approved the design 2026-12-23, building 2026-12-27). A small helper on each
-- team's Proxmox server asks ForgeRange for its flags and writes them into VMs
-- and containers from outside.
--
-- flag_helpers: one per Proxmox server. token_hash = sha256 of its key; guests =
--   the VMs and containers it saw last.
-- event_objectives gains where a flag goes: asset_id (the Proxmox server), vmid
--   and place ('user' or 'root'). All null = put on the box by hand, as before.
--   rotate_at: when it gets its next flag. box_state: what the helper found last
--   ('' = nothing yet).
-- event_objective_flags gains placed_at (first seen on the box) and waiting: the
--   next flag, made but not on the box yet. Until it is, the one before stays the
--   current one, so a box that is off never costs red a capture.
-- event_flag_alerts: a flag that was deleted or changed on the box. Repeats
--   within a short time are counted on one row.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.flag_helpers (
    asset_id uuid PRIMARY KEY REFERENCES forgerange.range_assets(id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    version integer DEFAULT 0 NOT NULL,
    installed_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen timestamp with time zone,
    guests jsonb DEFAULT '[]'::jsonb NOT NULL
);

ALTER TABLE forgerange.event_objectives
    ADD COLUMN asset_id uuid REFERENCES forgerange.range_assets(id) ON DELETE SET NULL,
    ADD COLUMN vmid integer,
    ADD COLUMN place text,
    ADD COLUMN rotate_at timestamp with time zone,
    ADD COLUMN box_state text DEFAULT '' NOT NULL,
    ADD COLUMN box_detail text DEFAULT '' NOT NULL,
    ADD COLUMN box_checked_at timestamp with time zone,
    ADD CONSTRAINT event_objectives_place_check CHECK (
        place IS NULL OR (place IN ('user', 'root') AND kind = 'flag' AND vmid IS NOT NULL));
CREATE INDEX event_objectives_asset ON forgerange.event_objectives (asset_id) WHERE asset_id IS NOT NULL;

ALTER TABLE forgerange.event_objective_flags
    ADD COLUMN placed_at timestamp with time zone,
    ADD COLUMN waiting boolean DEFAULT false NOT NULL;
DROP INDEX forgerange.event_objective_flags_current;
-- One current flag per objective, and at most one waiting to replace it.
CREATE UNIQUE INDEX event_objective_flags_current
    ON forgerange.event_objective_flags (objective_id) WHERE good_until IS NULL AND NOT waiting;
CREATE UNIQUE INDEX event_objective_flags_waiting
    ON forgerange.event_objective_flags (objective_id) WHERE waiting;

CREATE TABLE forgerange.event_flag_alerts (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    objective_id uuid NOT NULL REFERENCES forgerange.event_objectives(id) ON DELETE CASCADE,
    kind text NOT NULL,
    first_at timestamp with time zone DEFAULT now() NOT NULL,
    last_at timestamp with time zone DEFAULT now() NOT NULL,
    times integer DEFAULT 1 NOT NULL,
    CONSTRAINT event_flag_alerts_kind_check CHECK (kind IN ('deleted', 'changed', 'old', 'rights'))
);
CREATE INDEX event_flag_alerts_event ON forgerange.event_flag_alerts (event_id, last_at);
