-- 032_self_registration.sql
--
-- Servers register themselves in the Range inventory.
--
-- A student installs the range package direwolf-register (or, on a red Kali
-- box, direwolf-redcell) from mirror.lab and runs `dw-register CODE`. The code
-- is a one-time enrollment code the teacher made in ForgeRange. The box sends
-- its name, addresses and services; ForgeRange adds it to the inventory and
-- to the team. No token or key is left on the box.
--
-- 1. enrollment_codes: only a hash of each code is kept. A blue code belongs
--    to one team; a red code puts the box in the red zone. Codes run out
--    (expires_at) and have a number of uses.
-- 2. team_markers: one marker string per team. The box saves it in
--    /etc/direwolf/marker; range packages (dw-site-starter, dw-seed-*) plant
--    it; the service checker's integrity level looks for it. Not a secret.
-- 3. asset_services: what a registered box says it serves (website on TCP 80,
--    dns on UDP 53, ...), so the service checker's list writes itself.
-- 4. range_assets.added_by gets 'self_register'.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.enrollment_codes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    code_hash text NOT NULL,
    side text NOT NULL,
    team_id uuid,
    label text DEFAULT ''::text NOT NULL,
    uses_left integer NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    last_used_at timestamp with time zone,
    CONSTRAINT enrollment_codes_pkey PRIMARY KEY (id),
    CONSTRAINT enrollment_codes_code_hash_key UNIQUE (code_hash),
    CONSTRAINT enrollment_codes_team_id_fkey FOREIGN KEY (team_id)
        REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    CONSTRAINT enrollment_codes_side_check CHECK (side = ANY (ARRAY['blue', 'red'])),
    CONSTRAINT enrollment_codes_blue_team_check CHECK (side <> 'blue' OR team_id IS NOT NULL),
    CONSTRAINT enrollment_codes_uses_check CHECK (uses_left >= 0)
);

CREATE TABLE forgerange.team_markers (
    team_id uuid NOT NULL,
    marker text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT team_markers_pkey PRIMARY KEY (team_id),
    CONSTRAINT team_markers_marker_key UNIQUE (marker),
    CONSTRAINT team_markers_team_id_fkey FOREIGN KEY (team_id)
        REFERENCES forgerange.teams(id) ON DELETE CASCADE,
    CONSTRAINT team_markers_marker_check CHECK (marker ~ '^dw-[a-z0-9-]{8,60}$')
);

CREATE TABLE forgerange.asset_services (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    asset_id uuid NOT NULL,
    service text NOT NULL,
    address inet NOT NULL,
    port integer NOT NULL,
    proto text DEFAULT 'tcp'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT asset_services_pkey PRIMARY KEY (id),
    CONSTRAINT asset_services_asset_id_fkey FOREIGN KEY (asset_id)
        REFERENCES forgerange.range_assets(id) ON DELETE CASCADE,
    CONSTRAINT asset_services_unique UNIQUE (asset_id, service, port, proto),
    CONSTRAINT asset_services_service_check CHECK (service ~ '^[a-z0-9_-]{1,30}$'),
    CONSTRAINT asset_services_port_check CHECK (port >= 1 AND port <= 65535),
    CONSTRAINT asset_services_proto_check CHECK (proto = ANY (ARRAY['tcp', 'udp']))
);

ALTER TABLE forgerange.range_assets DROP CONSTRAINT range_assets_added_by_check;
ALTER TABLE forgerange.range_assets ADD CONSTRAINT range_assets_added_by_check
    CHECK (added_by = ANY (ARRAY[
        'hand', 'import', 'core_build', 'proxmox_server', 'practice_setup',
        'backup_server', 'self_register']));

COMMENT ON TABLE forgerange.enrollment_codes IS
    'One-time codes for dw-register (range package). Only a hash of the code is kept.';
COMMENT ON TABLE forgerange.team_markers IS
    'Each team''s marker: planted by range packages, looked for by the service checker. Not a secret.';
COMMENT ON TABLE forgerange.asset_services IS
    'What a self-registered box serves, for the service checker.';
COMMENT ON COLUMN forgerange.range_assets.added_by IS
    'hand, import, the ForgeRange build that added it (core_build, proxmox_server, practice_setup, backup_server), or self_register (dw-register).';
