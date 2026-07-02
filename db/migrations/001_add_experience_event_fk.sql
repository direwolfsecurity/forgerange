-- 001_add_experience_event_fk.sql
--
-- Event->Experience seam: an Experience may optionally belong to a parent
-- Event (multi-party container: competition/bracket/series). NULL event_id
-- means a standalone lab, which remains the default. ON DELETE SET NULL:
-- deleting an Event detaches its Experiences into standalone rather than
-- destroying authored work.

ALTER TABLE forgerange.experiences ADD COLUMN event_id uuid;

ALTER TABLE forgerange.experiences
  ADD CONSTRAINT experiences_event_fk
  FOREIGN KEY (event_id) REFERENCES forgerange.events(id) ON DELETE SET NULL;
