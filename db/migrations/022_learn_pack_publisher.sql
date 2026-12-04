-- 022_learn_pack_publisher.sql
--
-- Learn: who puts a pack out and when, like any published content. Teachers
-- run their own ForgeRange and write their own packs, so a pack carries its
-- credit line and release history (learn repo pack.json, since 2026-12-04).
--
-- - publisher: who puts it out ("Dire Wolf Security", a school, a teacher).
-- - license:   its Creative Commons license ("CC-BY-SA-4.0", ...).
-- - released:  the day this version came out.
-- - changes:   every version, newest first: [{version, date, notes}].
--
-- Packs loaded before this keep empty values until they are loaded again.
-- Additive. Apply BEFORE restarting a backend that includes it.

ALTER TABLE forgerange.content_packs
    ADD COLUMN publisher text DEFAULT ''::text NOT NULL,
    ADD COLUMN license text DEFAULT ''::text NOT NULL,
    ADD COLUMN released date,
    ADD COLUMN changes jsonb DEFAULT '[]'::jsonb NOT NULL;
