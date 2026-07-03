-- 002_add_event_org.sql
--
-- Make events tenant-scoped. A set org_id = single-org event (same-org teams
-- only); NULL = platform event (cross-org teams, super_admin-managed).
--
-- ON DELETE SET NULL: organizations are soft-deactivated, never hard-deleted,
-- and all scoring/performance data must be retained. Even on the discouraged
-- delete path this preserves the event (and its team enrollments), detaching it
-- to platform-level rather than destroying authored/competition data.

ALTER TABLE forgerange.events ADD COLUMN org_id uuid;

ALTER TABLE forgerange.events
  ADD CONSTRAINT events_org_fk
  FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;
