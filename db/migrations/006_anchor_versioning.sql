-- 006_anchor_versioning.sql
--
-- Evidence-based anchor immutability. Once any award exists against an
-- anchor (someone has played it), that anchor is frozen: its definition, its
-- rules and its context requirements can no longer change, and it cannot be
-- deleted. Edits go to a copy that carries lineage back to the original, so
-- every award stays traceable to the exact anchor version that produced it.
-- The existing "operational experiences are locked" rule is unchanged and
-- separate (enforced in the API).
--
-- Four changes:
--
-- 1. Lineage on anchors: source_anchor_id (the anchor this one was copied
--    from), version (1 for an original; source.version + 1 for a copy
--    that replaces it in the same experience) and root_anchor_id (the
--    original at the start of the chain; an original is its own root).
--    root_anchor_id is what skill credit is counted by: every version of an
--    anchor shares one root, so an award on v1 and another on v2 are one
--    credit, not two. The database sets it on insert and refuses to let it
--    or source_anchor_id change afterwards.
--
-- 2. Key uniqueness moves from every anchor to ENABLED anchors only. A copy
--    takes over the original's key and the original is retired
--    (enabled = false), so the old full UNIQUE (experience_id, key) cannot
--    hold. At most one enabled anchor per (experience, key).
--
-- 3. anchor_awards.anchor_id: ON DELETE CASCADE -> RESTRICT. Deleting an
--    anchor used to delete its awards silently.
--
-- 4. Triggers that enforce the freeze in the database itself, so it holds
--    against ad-hoc SQL and any code path that skips the API guard:
--      - anchors: UPDATE/DELETE of an awarded anchor is rejected, except an
--        UPDATE that changes nothing but `enabled` (that is how an original
--        is retired when its copy takes over).
--      - anchor_rules, anchor_context_requirements: INSERT/UPDATE/DELETE
--        against an awarded anchor is rejected. The rules are what the
--        anchor means; freezing the anchor row alone would not freeze it.
--
-- Consequences worth knowing:
--   - Deleting an experience that has any awarded anchor now fails (the
--     cascade to anchors hits the trigger). Archive it instead.
--   - Deleting a framework or dimension that an awarded anchor points at
--     fails too (ON DELETE SET NULL would have to update the frozen row).
--
-- Existing data (checked 2026-11-16): 5 anchors, none disabled, no duplicate
-- (experience_id, key); 2 awards on 2 anchors. Every existing anchor becomes
-- version 1 with no source and itself as root. No existing column is
-- rewritten.

-- ---------------------------------------------------------------------------
-- 1. Lineage
-- ---------------------------------------------------------------------------
ALTER TABLE forgerange.anchors
  ADD COLUMN source_anchor_id uuid,
  ADD COLUMN root_anchor_id uuid,
  ADD COLUMN version integer NOT NULL DEFAULT 1,
  ADD CONSTRAINT anchors_source_anchor_id_fkey
    FOREIGN KEY (source_anchor_id) REFERENCES forgerange.anchors(id)
    ON DELETE RESTRICT,
  ADD CONSTRAINT anchors_version_check CHECK (version >= 1),
  ADD CONSTRAINT anchors_source_not_self_check CHECK (source_anchor_id <> id);

-- Every existing anchor is an original, so it is its own root.
UPDATE forgerange.anchors SET root_anchor_id = id;

-- NO ACTION, not RESTRICT: an original references itself here, and RESTRICT
-- would stop it ever being deleted. Deleting an original that still has
-- copies is already blocked by anchors_source_anchor_id_fkey.
ALTER TABLE forgerange.anchors
  ALTER COLUMN root_anchor_id SET NOT NULL,
  ADD CONSTRAINT anchors_root_anchor_id_fkey
    FOREIGN KEY (root_anchor_id) REFERENCES forgerange.anchors(id)
    ON DELETE NO ACTION,
  ADD CONSTRAINT anchors_root_matches_source_check
    CHECK ((source_anchor_id IS NULL) = (root_anchor_id = id));

CREATE INDEX ix_anchors_source_anchor
  ON forgerange.anchors (source_anchor_id);

CREATE INDEX ix_anchors_root_anchor
  ON forgerange.anchors (root_anchor_id);

-- The root is derived, never supplied: an original is its own root, a copy
-- inherits its source's. Whatever the INSERT passes is overwritten. After
-- that, lineage is fixed for the life of the row.
CREATE FUNCTION forgerange.anchors_set_lineage() RETURNS trigger
  LANGUAGE plpgsql
AS $$
DECLARE
  source_root uuid;
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.source_anchor_id IS NULL THEN
      NEW.root_anchor_id := NEW.id;
    ELSE
      SELECT root_anchor_id INTO source_root
        FROM forgerange.anchors
       WHERE id = NEW.source_anchor_id;
      IF source_root IS NULL THEN
        RAISE EXCEPTION 'source anchor % does not exist', NEW.source_anchor_id
          USING ERRCODE = 'foreign_key_violation';
      END IF;
      NEW.root_anchor_id := source_root;
    END IF;
    RETURN NEW;
  END IF;

  IF NEW.id <> OLD.id
     OR NEW.source_anchor_id IS DISTINCT FROM OLD.source_anchor_id
     OR NEW.root_anchor_id IS DISTINCT FROM OLD.root_anchor_id THEN
    RAISE EXCEPTION
      'anchor % lineage (id, source_anchor_id, root_anchor_id) cannot change',
      OLD.id
      USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER anchors_set_lineage
  BEFORE INSERT OR UPDATE ON forgerange.anchors
  FOR EACH ROW EXECUTE FUNCTION forgerange.anchors_set_lineage();

-- ---------------------------------------------------------------------------
-- 2. One ENABLED anchor per (experience, key)
-- ---------------------------------------------------------------------------
ALTER TABLE forgerange.anchors
  DROP CONSTRAINT anchors_experience_id_key_key;

CREATE UNIQUE INDEX anchors_experience_key_enabled_uidx
  ON forgerange.anchors (experience_id, key)
  WHERE enabled;

-- ---------------------------------------------------------------------------
-- 3. Awards are never deleted by deleting their anchor
-- ---------------------------------------------------------------------------
ALTER TABLE forgerange.anchor_awards
  DROP CONSTRAINT anchor_awards_anchor_id_fkey,
  ADD CONSTRAINT anchor_awards_anchor_id_fkey
    FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id)
    ON DELETE RESTRICT;

-- ---------------------------------------------------------------------------
-- 4. Freeze triggers
-- ---------------------------------------------------------------------------
CREATE FUNCTION forgerange.anchors_guard_awarded() RETURNS trigger
  LANGUAGE plpgsql
AS $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM forgerange.anchor_awards WHERE anchor_id = OLD.id
  ) THEN
    IF TG_OP = 'DELETE' THEN
      RETURN OLD;
    END IF;
    RETURN NEW;
  END IF;

  -- Awarded. The only change allowed is retiring / re-enabling.
  IF TG_OP = 'UPDATE'
     AND (to_jsonb(NEW) - 'enabled') = (to_jsonb(OLD) - 'enabled') THEN
    RETURN NEW;
  END IF;

  RAISE EXCEPTION
    'anchor % has awards and is immutable; copy it to edit', OLD.id
    USING ERRCODE = 'restrict_violation';
END;
$$;

CREATE TRIGGER anchors_guard_awarded
  BEFORE UPDATE OR DELETE ON forgerange.anchors
  FOR EACH ROW EXECUTE FUNCTION forgerange.anchors_guard_awarded();

CREATE FUNCTION forgerange.anchor_children_guard_awarded() RETURNS trigger
  LANGUAGE plpgsql
AS $$
DECLARE
  affected uuid[];
BEGIN
  IF TG_OP = 'INSERT' THEN
    affected := ARRAY[NEW.anchor_id];
  ELSIF TG_OP = 'DELETE' THEN
    affected := ARRAY[OLD.anchor_id];
  ELSE
    affected := ARRAY[OLD.anchor_id, NEW.anchor_id];
  END IF;

  IF EXISTS (
    SELECT 1 FROM forgerange.anchor_awards WHERE anchor_id = ANY (affected)
  ) THEN
    RAISE EXCEPTION
      '% on % rejected: anchor has awards and is immutable; copy it to edit',
      TG_OP, TG_TABLE_NAME
      USING ERRCODE = 'restrict_violation';
  END IF;

  IF TG_OP = 'DELETE' THEN
    RETURN OLD;
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER anchor_rules_guard_awarded
  BEFORE INSERT OR UPDATE OR DELETE ON forgerange.anchor_rules
  FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_children_guard_awarded();

CREATE TRIGGER anchor_context_requirements_guard_awarded
  BEFORE INSERT OR UPDATE OR DELETE ON forgerange.anchor_context_requirements
  FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_children_guard_awarded();
