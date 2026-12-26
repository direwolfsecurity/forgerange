-- 044_team_backups.sql
--
-- ForgeRange's login on the backup server for the student teams' sections (Tim
-- 2026-12-26). Each team's Proxmox server backs up to a section (namespace) of
-- its own under "teams", with a token of its own. This login makes those
-- sections and tokens, and can't reach anything outside "teams".
--
-- Null until the backup server is connected again (Admin > Proxmox).
-- teams_secret_encrypted: its password, encrypted with FORGERANGE_FERNET_KEY.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.practice_backup_servers
    ADD COLUMN teams_username text,
    ADD COLUMN teams_secret_encrypted text;
