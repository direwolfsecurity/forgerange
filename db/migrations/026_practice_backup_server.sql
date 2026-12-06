-- 026_practice_backup_server.sql
--
-- Practice servers set up from ForgeRange (Admin -> Proxmox -> Set up a
-- practice server): the lab templates are copied between practice servers
-- through a Proxmox Backup Server instead of being rebuilt on each one.
-- This is that backup server. ForgeRange adds it as storage on each practice
-- server it sets up, backs the templates up from a server that has them, and
-- restores them on a server that does not.
--
-- secret_encrypted is a PBS API token secret, Fernet-encrypted like the
-- Proxmox node passwords. One row is used (the newest).
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.practice_backup_servers (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    server text NOT NULL,
    port integer NOT NULL DEFAULT 8007 CHECK (port BETWEEN 1 AND 65535),
    datastore text NOT NULL CHECK (datastore ~ '^[A-Za-z0-9_][A-Za-z0-9._-]{0,63}$'),
    username text NOT NULL CHECK (username ~ '^[^\s!]+@[^\s!]+![A-Za-z0-9._-]+$'),
    secret_encrypted text NOT NULL,
    fingerprint text NOT NULL
        CHECK (fingerprint ~ '^([0-9A-F]{2}:){31}[0-9A-F]{2}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
