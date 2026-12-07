-- 028_admin_events.sql
--
-- The admin log: what teachers and admins did to the range from ForgeRange,
-- and how it went. Shown on Range > Logs beside the lab runs and the
-- session timeline.
--
--   kind     what happened, e.g. lab.stop, lab.extend, server.setup,
--            server.add, server.edit, server.remove, backup.connect
--   server   the Proxmox (or backup) server's name, when there is one
--   target   what it was done to, e.g. a handle or a lab run id
--   ok       false when it failed; detail then says why
--
-- No passwords or token secrets ever go in detail.
-- Append-only from the app. Additive. Apply BEFORE restarting a backend
-- that includes it.

CREATE TABLE forgerange.admin_events (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor_id uuid REFERENCES forgerange.users(id) ON DELETE SET NULL,
    kind text NOT NULL CHECK (kind ~ '^[a-z]+(\.[a-z_]+)+$'),
    server text,
    target text,
    ok boolean NOT NULL DEFAULT true,
    detail text NOT NULL DEFAULT ''
);

CREATE INDEX admin_events_at ON forgerange.admin_events (at DESC);
