-- 024_practice_lab_packs.sql
--
-- Practice labs: one more pack type, "lab" (a hands-on VM lab from the labs
-- repo: machines, setup, tasks and questions). It is loaded through the same
-- Content library and keeps its machines/setup/objective in
-- content_packs.settings and its tasks in content_packs.items, so only the
-- type list changes. Runs and scoring come in a later migration.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.content_packs
    DROP CONSTRAINT content_packs_type_check;

ALTER TABLE forgerange.content_packs
    ADD CONSTRAINT content_packs_type_check
    CHECK (type = ANY (ARRAY['flashcards'::text, 'pcap'::text, 'packets'::text, 'netmap'::text, 'lab'::text]));
