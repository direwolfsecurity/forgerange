-- 021_learn_pcap_exercises.sql
--
-- Learn: PCAP exercises (pack type "pcap"). A pack names a scenario that
-- ForgeRange builds (ARP first), its options, and questions whose answers
-- are worked out from each student's own capture.
--
-- - content_packs.settings: the exercise's scenario, options and intro.
--   (Its questions go in content_packs.items, like flash cards.)
-- - learn_attempts.seed: the secret seed of one try's capture. The capture
--   and its answers are made again from it when needed; no file is kept.
--   Never shown to students. NULL for flash card tries.
-- - learn_attempts.generator: which scenario version made it ("arp@1"), so a
--   try started before a ForgeRange update is not checked against a
--   different capture.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.content_packs
    ADD COLUMN settings jsonb DEFAULT '{}'::jsonb NOT NULL;

ALTER TABLE forgerange.content_packs
    DROP CONSTRAINT content_packs_type_check;

ALTER TABLE forgerange.content_packs
    ADD CONSTRAINT content_packs_type_check CHECK (type = ANY (ARRAY['flashcards'::text, 'pcap'::text]));

ALTER TABLE forgerange.learn_attempts
    ADD COLUMN seed bigint,
    ADD COLUMN generator text;
