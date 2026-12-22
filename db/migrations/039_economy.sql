-- 039_economy.sql
--
-- ClassCoin economy (Tim 2026-12-22): ForgeRange owns the player list and
-- sends it to every resource server (ClassCoin, Electricity, Water ...), and
-- students open a resource from ForgeRange with no second password.
--
-- economy_resources: one row per resource server, from the forgerange.json
--   that economy/build-economy.sh writes (classcoin repo). It belongs to one
--   organization: only that organization's players are sent.
--   token_encrypted: the server's limited token (players and rigs, no reset),
--     Fernet-encrypted like the Proxmox passwords.
--   info: the server's own name, unit and ports, as it reported them.
--   seen_addresses: {alias: wallet address} as this server had them after the
--     last send. A different address there now means the student linked a new one.
--   last_sync: what happened at the last send (counts, names skipped, error).
--
-- users.wallet_address: the player's wallet, the same on every resource. The
--   student links it once, on any resource.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.economy_resources (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES forgerange.organizations(id) ON DELETE CASCADE,
    name text NOT NULL,
    position integer DEFAULT 0 NOT NULL,
    url text NOT NULL,
    public_url text NOT NULL,
    token_encrypted text NOT NULL,
    ca_pem text NOT NULL,
    info jsonb DEFAULT '{}'::jsonb NOT NULL,
    seen_addresses jsonb DEFAULT '{}'::jsonb NOT NULL,
    last_sync jsonb,
    last_sync_at timestamptz,
    created_at timestamptz DEFAULT now() NOT NULL,
    UNIQUE (org_id, name)
);

ALTER TABLE forgerange.users
    ADD COLUMN wallet_address text;
