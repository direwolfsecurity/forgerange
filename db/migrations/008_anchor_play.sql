-- 008_anchor_play.sql
--
-- Player-facing anchors: Prompt / Claim / Proof. PROVISIONAL design — see
-- docs/anchor_play_slice_plan.md. Additive only: every new column has a
-- default, so existing anchors, rules and awards are untouched and keep
-- behaving exactly as before (they become claim_type 'observed', listed).
--
-- Independent of 007 (experience copy lineage); the two can be applied in
-- either order. Apply this BEFORE restarting a backend that includes the
-- matching models: the Anchor model selects the new columns.
--
-- 1. anchors: prompt, visibility, reveal_reason, claim_type, claim_spec.
--      claim_type  observed  no player input; sensor evidence only (today's
--                            behaviour)
--                  flag      a per-session secret found in the environment
--                            and submitted by the player
--                  answer    a typed answer, matched by claim_spec
--    claim_spec is the author's answer key. It is never returned by any
--    player-facing endpoint.
--    "Token" is reserved for the economy currency; this is a FLAG.
--    The 006 freeze trigger compares whole rows (minus `enabled`), so these
--    columns are frozen once an anchor has awards with no trigger change.
--
-- 2. session_anchor_flags: the flag issued to a session for a flag anchor.
--    UNIQUE(flag) makes "whose flag is this?" one lookup, which is how a flag
--    submitted from another session is recognised as a contradiction.
--
-- 3. anchor_claims: one row per player attempt, win or lose. Evidence, not a
--    penalty. Append-only: UPDATE is rejected except for the two columns set
--    once after the xAPI statement is sent. DELETE is allowed only so that
--    removing a session or participant can cascade; the application never
--    deletes.
--
-- No points column, no team column. Anchor effects (story beat, economy
-- tokens, territory) are a later additive table.

-- ---------------------------------------------------------------------------
-- 1. anchors
-- ---------------------------------------------------------------------------
ALTER TABLE forgerange.anchors
  ADD COLUMN prompt text,
  ADD COLUMN visibility text NOT NULL DEFAULT 'listed',
  ADD COLUMN reveal_reason text,
  ADD COLUMN claim_type text NOT NULL DEFAULT 'observed',
  ADD COLUMN claim_spec jsonb NOT NULL DEFAULT '{}'::jsonb,
  ADD CONSTRAINT anchors_visibility_check
    CHECK (visibility IN ('listed', 'hidden_until_earned', 'hidden_until_debrief')),
  ADD CONSTRAINT anchors_claim_type_check
    CHECK (claim_type IN ('observed', 'flag', 'answer')),
  -- A hidden anchor is always revealed eventually, with the reason.
  ADD CONSTRAINT anchors_hidden_reveal_reason_check
    CHECK (visibility = 'listed' OR (reveal_reason IS NOT NULL AND btrim(reveal_reason) <> '')),
  -- A player cannot answer what they cannot see; hidden anchors are found
  -- (flag) or observed, never typed into.
  ADD CONSTRAINT anchors_hidden_not_answer_check
    CHECK (visibility = 'listed' OR claim_type <> 'answer');

-- ---------------------------------------------------------------------------
-- 2. session_anchor_flags
-- ---------------------------------------------------------------------------
CREATE TABLE forgerange.session_anchor_flags (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL
        REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE,
    anchor_id uuid NOT NULL
        REFERENCES forgerange.anchors(id) ON DELETE RESTRICT,
    flag text NOT NULL,
    issued_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT session_anchor_flags_flag_key UNIQUE (flag),
    CONSTRAINT session_anchor_flags_session_anchor_key UNIQUE (session_id, anchor_id)
);

CREATE INDEX session_anchor_flags_anchor_idx
  ON forgerange.session_anchor_flags (anchor_id);

-- ---------------------------------------------------------------------------
-- 3. anchor_claims
-- ---------------------------------------------------------------------------
CREATE TABLE forgerange.anchor_claims (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id uuid NOT NULL
        REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE,
    participant_id uuid NOT NULL
        REFERENCES forgerange.participants(id) ON DELETE CASCADE,
    -- Null when a flag submitted without naming an anchor matched nothing.
    anchor_id uuid
        REFERENCES forgerange.anchors(id) ON DELETE RESTRICT,
    claim_type text NOT NULL,
    value_text text NOT NULL,
    value_hash text NOT NULL,
    proof_text text,
    outcome text NOT NULL,
    reason text,
    -- Set when the flag belongs to a different session (the contradiction).
    contradiction_session_id uuid
        REFERENCES forgerange.experience_sessions(id) ON DELETE SET NULL,
    evidence_record_id uuid
        REFERENCES forgerange.evidence_records(id) ON DELETE SET NULL,
    emit_error text,
    created_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT anchor_claims_claim_type_check
        CHECK (claim_type IN ('flag', 'answer')),
    CONSTRAINT anchor_claims_outcome_check
        CHECK (outcome IN ('accepted', 'rejected', 'already_awarded', 'contradiction', 'rate_limited')),
    CONSTRAINT anchor_claims_value_len_check CHECK (char_length(value_text) <= 500),
    CONSTRAINT anchor_claims_proof_len_check CHECK (proof_text IS NULL OR char_length(proof_text) <= 2000)
);

-- Rate limiting counts a participant's recent attempts.
CREATE INDEX anchor_claims_participant_idx
  ON forgerange.anchor_claims (participant_id, claim_type, anchor_id, created_at);
CREATE INDEX anchor_claims_session_idx
  ON forgerange.anchor_claims (session_id, created_at);
CREATE INDEX anchor_claims_contradiction_idx
  ON forgerange.anchor_claims (outcome) WHERE outcome = 'contradiction';

CREATE FUNCTION forgerange.anchor_claims_append_only() RETURNS trigger
  LANGUAGE plpgsql
AS $$
BEGIN
  -- Only evidence_record_id and emit_error may change, once the statement
  -- has been sent (or has failed to send). contradiction_session_id may only
  -- be cleared (the ON DELETE SET NULL of the session it points at).
  IF (to_jsonb(NEW) - 'evidence_record_id' - 'emit_error' - 'contradiction_session_id')
     IS DISTINCT FROM
     (to_jsonb(OLD) - 'evidence_record_id' - 'emit_error' - 'contradiction_session_id')
     OR (NEW.contradiction_session_id IS NOT NULL
         AND NEW.contradiction_session_id IS DISTINCT FROM OLD.contradiction_session_id) THEN
    RAISE EXCEPTION 'anchor_claims is append-only'
      USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER anchor_claims_append_only
  BEFORE UPDATE ON forgerange.anchor_claims
  FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_claims_append_only();
