-- 046_box_flags.sql
--
-- The backup way onto a box for event flags (design step 3, Tim approved
-- 2026-12-23). A box that ran dw-register has a key of its own and fetches its
-- flags over HTTPS when the flag helper on its Proxmox server can't write them.
-- It is also the only way onto a box that isn't on Proxmox, such as a Pi.
--
-- box_keys: one per registered box. token_hash = sha256 of its key, null while
--   the white cell has taken it back. open_until: until then the box may get a
--   new key without showing the old one.
-- event_objectives gains box_ref (which registered box this is: the helper reads
--   its machine-id and name), self_checked_at and self_detail (the box's own last
--   report). box_state stays what the helper found.
-- A flag on a registered box has asset_id = that box, place, and no vmid.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.box_keys (
    asset_id uuid PRIMARY KEY REFERENCES forgerange.range_assets(id) ON DELETE CASCADE,
    token_hash text UNIQUE,
    made_at timestamp with time zone DEFAULT now() NOT NULL,
    last_seen timestamp with time zone,
    open_until timestamp with time zone
);

ALTER TABLE forgerange.event_objectives
    ADD COLUMN box_ref text DEFAULT '' NOT NULL,
    ADD COLUMN self_checked_at timestamp with time zone,
    ADD COLUMN self_detail text DEFAULT '' NOT NULL,
    DROP CONSTRAINT event_objectives_place_check,
    ADD CONSTRAINT event_objectives_place_check CHECK (
        place IS NULL OR (place IN ('user', 'root') AND kind = 'flag'));
