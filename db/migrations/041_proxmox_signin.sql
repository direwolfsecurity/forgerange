-- 041_proxmox_signin.sql
--
-- One login for the teams' Proxmox servers (Tim 2026-12-23): Proxmox asks
-- ForgeRange who the student is (OpenID Connect), instead of its own password.
--
-- proxmox_signins: one row per server that has it turned on. ForgeRange is a
--   separate sign-in service to each server, with its own secret and its own
--   signing key, so nothing made for one server is good on another.
--   issuer: this server's sign-in address on ForgeRange, exactly as Proxmox has it.
--   origin: the Proxmox web address students are sent back to.
--   secret_hash: sha256 of the secret Proxmox proves itself with.
--   signing_key_encrypted: an RSA key, encrypted with FORGERANGE_FERNET_KEY.
-- proxmox_signin_codes: the one-time codes a browser carries back to Proxmox.
--   Good for one minute, used once, kept only as a hash.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.proxmox_signins (
    asset_id uuid PRIMARY KEY REFERENCES forgerange.range_assets(id) ON DELETE CASCADE,
    client_id text NOT NULL UNIQUE,
    secret_hash text NOT NULL,
    issuer text NOT NULL,
    origin text NOT NULL,
    fingerprint text NOT NULL,
    signing_key_encrypted text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE TABLE forgerange.proxmox_signin_codes (
    code_hash text PRIMARY KEY,
    asset_id uuid NOT NULL REFERENCES forgerange.proxmox_signins(asset_id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES forgerange.users(id) ON DELETE CASCADE,
    nonce text NOT NULL,
    challenge text NOT NULL,
    expires_at timestamp with time zone NOT NULL
);
