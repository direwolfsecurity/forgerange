-- 043_phone_codes.sql
--
-- Optional phone codes (2FA, TOTP) for teacher and admin logins (Tim
-- 2026-12-26). Off unless a person turns it on for their own account, so a
-- small install never has to know about it. Works without internet.
--
--   secret_encrypted: what the phone app holds too, encrypted with FORGERANGE_FERNET_KEY.
--   on_since: null until the first code from the phone was right. Only then is it asked for.
--   last_step: the 30-second step of the last code used, so no code works twice.
--   recovery_hashes: sha256 of the one-time recovery codes that are left.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.user_phone_codes (
    user_id uuid PRIMARY KEY REFERENCES forgerange.users(id) ON DELETE CASCADE,
    secret_encrypted text NOT NULL,
    on_since timestamp with time zone,
    last_step bigint DEFAULT 0 NOT NULL,
    recovery_hashes text[] DEFAULT '{}'::text[] NOT NULL
);
