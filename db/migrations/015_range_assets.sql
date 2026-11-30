-- 015_range_assets.sql
--
-- The range asset inventory: every device the range is built from (the core
-- switch, the edge routers, the seat Firepowers, the grey and white cell
-- servers, the Proxmox hosts). It is the first range-management table. It
-- holds what a device IS and how to reach it, never how to log in: there is
-- no password column on purpose, and the API refuses text that looks like one.
--
-- This is separate from proxmox_nodes / proxmox_vms, which are what the
-- runtime provisions and controls. An asset here is only described.
--
-- The *_name columns are how other tools name the same device (Oxidized node
-- name, core-check line, greyctl). They let ForgeRange read live status from
-- those tools later without guessing.
--
-- Additive. Apply BEFORE restarting a backend that includes
-- /api/range/assets; until then those endpoints 500.

CREATE TABLE forgerange.range_assets (
    id            uuid        DEFAULT gen_random_uuid() NOT NULL,
    name          text        NOT NULL,
    kind          text        NOT NULL,
    zone          text        NOT NULL,
    role          text        DEFAULT ''::text NOT NULL,
    platform      text,
    mgmt_address  inet,
    addresses     jsonb       DEFAULT '[]'::jsonb NOT NULL,
    seat_network  cidr,
    host          text,
    login_user    text,
    ssh_alias     text,
    build_guide   text,
    status        text        DEFAULT 'planned'::text NOT NULL,
    oxidized_name text,
    check_name    text,
    greyctl_name  text,
    notes         text        DEFAULT ''::text NOT NULL,
    created_at    timestamp with time zone DEFAULT now() NOT NULL,
    updated_at    timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT range_assets_pkey PRIMARY KEY (id),
    CONSTRAINT range_assets_name_key UNIQUE (name),
    CONSTRAINT range_assets_kind_check CHECK (kind = ANY (ARRAY[
        'switch', 'router', 'firewall', 'hypervisor', 'vm', 'container',
        'pi', 'appliance', 'other'])),
    CONSTRAINT range_assets_zone_check CHECK (zone = ANY (ARRAY[
        'core', 'grey', 'white', 'red', 'seat', 'targets', 'city',
        'infrastructure'])),
    CONSTRAINT range_assets_status_check CHECK (status = ANY (ARRAY[
        'planned', 'building', 'built', 'verified', 'not_deployed',
        'retired'])),
    CONSTRAINT range_assets_addresses_array CHECK (jsonb_typeof(addresses) = 'array')
);

COMMENT ON TABLE forgerange.range_assets IS
    'Range asset inventory (devices, roles, addresses, login usernames). Never passwords.';
