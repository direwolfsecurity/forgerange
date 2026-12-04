-- 023_learn_more_pack_types.sql
--
-- Learn: two more pack types. "packets" = packet builder (build the reply
-- to a packet). "netmap" = network map exercises. Both keep their settings
-- in content_packs.settings and a secret seed per try in
-- learn_attempts.seed (from 021), so only the type list changes.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.content_packs
    DROP CONSTRAINT content_packs_type_check;

ALTER TABLE forgerange.content_packs
    ADD CONSTRAINT content_packs_type_check
    CHECK (type = ANY (ARRAY['flashcards'::text, 'pcap'::text, 'packets'::text, 'netmap'::text]));
