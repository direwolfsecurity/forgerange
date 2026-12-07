-- 027_proxmox_node_role.sql
--
-- Every Proxmox server says what it is for, asked when it is added:
--   practice        labs on demand (Practice); same as practice_labs = true
--   infrastructure  the grey and white core (internet, scoring, control)
--   red             a player server for the red side
--   blue            a player server for the blue side (a team's own Proxmox)
--
-- practice_labs stays the switch the Practice worker reads; the API keeps it
-- equal to (role = 'practice').
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.proxmox_nodes
    ADD COLUMN role text NOT NULL DEFAULT 'infrastructure'
        CHECK (role IN ('practice', 'infrastructure', 'red', 'blue'));

UPDATE forgerange.proxmox_nodes SET role = 'practice' WHERE practice_labs;
