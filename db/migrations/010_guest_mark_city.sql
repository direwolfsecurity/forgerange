-- 010_guest_mark_city.sql
--
-- Add a third guest purpose, 'city': assets that run the cyber city
-- (e.g. the MQTT broker). Same protection as 'platform' and 'development':
-- never stopped or destroyed by ForgeRange, not offered as session VMs.
-- (Physical city assets — PLCs, Arduinos, Pis — are not Proxmox guests and
-- are not covered by this table; they need their own registry, later.)
--
-- 009 is applied and is not edited: this replaces its CHECK constraint.
-- Apply BEFORE restarting a backend that accepts 'city', or marking a guest
-- 'city' fails with a constraint error. Existing rows are unaffected.

ALTER TABLE forgerange.proxmox_guest_marks
    DROP CONSTRAINT proxmox_guest_marks_purpose_check;

ALTER TABLE forgerange.proxmox_guest_marks
    ADD CONSTRAINT proxmox_guest_marks_purpose_check
    CHECK (purpose = ANY (ARRAY['platform'::text, 'development'::text, 'city'::text]));
