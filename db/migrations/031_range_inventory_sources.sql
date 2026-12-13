-- 031_range_inventory_sources.sql
--
-- The Range inventory becomes the one list of range devices.
--
-- 1. What Oxidized and rangeplay need to know about a device, so ForgeRange
--    can send them the list (oxidized-api PUT /v1/inventory, range repo):
--    oxidized_model (ios, asa, ...), oxidized_group (core, edge, firepower,
--    teamrouter: Oxidized picks the device login by group), ssh_port.
-- 2. Who added a device: added_by = hand (the Add form), import (an old CSV
--    import), core_build ("Build the grey core"), proxmox_server (Admin >
--    Proxmox), practice_setup (a practice server set up by ForgeRange) or
--    backup_server (the practice labs backup server). added_ref says which one
--    (the container ID, the server's ID). ForgeRange adds what it builds
--    itself: no more hand-kept CSV files.
--
-- Fills oxidized_model / oxidized_group for devices that already have an
-- oxidized_name, from the names the range uses (core, edge-N, fp-NNN,
-- rt-NNN), so the first list sent matches what Oxidized backs up today.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.range_assets
    ADD COLUMN oxidized_model text,
    ADD COLUMN oxidized_group text,
    ADD COLUMN ssh_port integer,
    ADD COLUMN added_by text DEFAULT 'hand'::text NOT NULL,
    ADD COLUMN added_ref text,
    ADD CONSTRAINT range_assets_oxidized_model_check
        CHECK (oxidized_model IS NULL OR oxidized_model ~ '^[a-z0-9_]{1,30}$'),
    ADD CONSTRAINT range_assets_oxidized_group_check
        CHECK (oxidized_group IS NULL OR oxidized_group ~ '^[a-z0-9_-]{1,30}$'),
    ADD CONSTRAINT range_assets_ssh_port_check
        CHECK (ssh_port IS NULL OR (ssh_port >= 1 AND ssh_port <= 65535)),
    ADD CONSTRAINT range_assets_added_by_check CHECK (added_by = ANY (ARRAY[
        'hand', 'import', 'core_build', 'proxmox_server', 'practice_setup',
        'backup_server']));

CREATE UNIQUE INDEX range_assets_added_ref_key
    ON forgerange.range_assets (added_by, added_ref)
    WHERE added_ref IS NOT NULL;

-- Devices that came in through the CSV import before this migration.
UPDATE forgerange.range_assets SET added_by = 'import';

UPDATE forgerange.range_assets SET oxidized_model = 'asa', oxidized_group = 'firepower'
    WHERE oxidized_name ~ '^fp-[0-9]+$';
UPDATE forgerange.range_assets SET oxidized_model = 'ios', oxidized_group = 'edge'
    WHERE oxidized_name ~ '^edge-[0-9]+$';
UPDATE forgerange.range_assets SET oxidized_model = 'ios', oxidized_group = 'teamrouter'
    WHERE oxidized_name ~ '^rt-[0-9]+$';
UPDATE forgerange.range_assets SET oxidized_model = 'ios', oxidized_group = 'core'
    WHERE oxidized_name = 'core';

COMMENT ON COLUMN forgerange.range_assets.oxidized_group IS
    'Oxidized group: picks the device login on the backup server (core, edge, firepower, teamrouter).';
COMMENT ON COLUMN forgerange.range_assets.added_by IS
    'hand, import, or the ForgeRange build that added it (core_build, proxmox_server, practice_setup, backup_server).';
