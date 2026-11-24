--
-- PostgreSQL database dump
--

\restrict 6xS8LxT56y0TFsfhrpHmX3QU8zrXnrAhvY165aNqeJeaBeXWbpi6KFGAvi94vCi

-- Dumped from database version 16.14 (Ubuntu 16.14-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: forgerange; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA forgerange;


--
-- Name: SCHEMA forgerange; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA forgerange IS 'ForgeRange Core Schema (users, events, targets, anchors, scoring)';


--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA public;


--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


--
-- Name: purser; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA purser;


--
-- Name: dreyfus_level; Type: TYPE; Schema: forgerange; Owner: -
--

CREATE TYPE forgerange.dreyfus_level AS ENUM (
    'novice',
    'advanced_beginner',
    'competent',
    'proficient',
    'expert'
);


--
-- Name: evidence_actor_type; Type: TYPE; Schema: forgerange; Owner: -
--

CREATE TYPE forgerange.evidence_actor_type AS ENUM (
    'user',
    'team',
    'system',
    'sensor'
);


--
-- Name: skill_edge_type; Type: TYPE; Schema: forgerange; Owner: -
--

CREATE TYPE forgerange.skill_edge_type AS ENUM (
    'prerequisite',
    'related',
    'reinforces'
);


--
-- Name: skill_node_kind; Type: TYPE; Schema: forgerange; Owner: -
--

CREATE TYPE forgerange.skill_node_kind AS ENUM (
    'capability',
    'tactic',
    'technique',
    'subtechnique'
);


--
-- Name: eventphase; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.eventphase AS ENUM (
    'prereg',
    'reg',
    'prep',
    'active',
    'pause',
    'reporting',
    'archive'
);


--
-- Name: roletype; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.roletype AS ENUM (
    'player',
    'team_leader',
    'admin'
);


--
-- Name: anchor_children_guard_awarded(); Type: FUNCTION; Schema: forgerange; Owner: -
--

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


--
-- Name: anchor_claims_append_only(); Type: FUNCTION; Schema: forgerange; Owner: -
--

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


--
-- Name: anchors_guard_awarded(); Type: FUNCTION; Schema: forgerange; Owner: -
--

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


--
-- Name: anchors_set_lineage(); Type: FUNCTION; Schema: forgerange; Owner: -
--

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


--
-- Name: experience_sessions_framing_immutable(); Type: FUNCTION; Schema: forgerange; Owner: -
--

CREATE FUNCTION forgerange.experience_sessions_framing_immutable() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF (NEW.dreyfus_level, NEW.instruction_level, NEW.environment_level, NEW.perspective,
        NEW.framing_source, NEW.framing, NEW.framing_hash)
       IS DISTINCT FROM
       (OLD.dreyfus_level, OLD.instruction_level, OLD.environment_level, OLD.perspective,
        OLD.framing_source, OLD.framing, OLD.framing_hash)
    THEN
        RAISE EXCEPTION 'experience_sessions framing is immutable once recorded (session %)', OLD.id;
    END IF;
    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: anchor_award_proposals; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchor_award_proposals (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    evidence_record_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    candidate_anchor_ids uuid[] NOT NULL,
    resolution text NOT NULL,
    resolved_anchor_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: anchor_awards; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchor_awards (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    anchor_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    evidence_record_id uuid,
    awarded_at timestamp with time zone DEFAULT now() NOT NULL,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    context_json jsonb
);


--
-- Name: anchor_claims; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchor_claims (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    session_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    anchor_id uuid,
    claim_type text NOT NULL,
    value_text text NOT NULL,
    value_hash text NOT NULL,
    proof_text text,
    outcome text NOT NULL,
    reason text,
    contradiction_session_id uuid,
    evidence_record_id uuid,
    emit_error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT anchor_claims_claim_type_check CHECK ((claim_type = ANY (ARRAY['flag'::text, 'answer'::text]))),
    CONSTRAINT anchor_claims_outcome_check CHECK ((outcome = ANY (ARRAY['accepted'::text, 'rejected'::text, 'already_awarded'::text, 'contradiction'::text, 'rate_limited'::text]))),
    CONSTRAINT anchor_claims_proof_len_check CHECK (((proof_text IS NULL) OR (char_length(proof_text) <= 2000))),
    CONSTRAINT anchor_claims_value_len_check CHECK ((char_length(value_text) <= 500))
);


--
-- Name: anchor_context_requirements; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchor_context_requirements (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    anchor_id uuid NOT NULL,
    skill_id uuid NOT NULL,
    dreyfus_level text NOT NULL,
    min_instruction_scaffolding text,
    min_environment_ambiguity text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT anchor_context_requirements_dreyfus_level_check CHECK ((dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])))
);


--
-- Name: anchor_rules; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchor_rules (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    anchor_id uuid NOT NULL,
    match_verb_iri text,
    match_object_iri_prefix text,
    target_instance_id uuid,
    require_target_instance_id boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: anchors; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.anchors (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    experience_id uuid NOT NULL,
    key text NOT NULL,
    name text NOT NULL,
    description text,
    enabled boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    framework_id uuid,
    dimension_key text,
    assertion_semantics jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_anchor_id uuid,
    root_anchor_id uuid NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    prompt text,
    visibility text DEFAULT 'listed'::text NOT NULL,
    reveal_reason text,
    claim_type text DEFAULT 'observed'::text NOT NULL,
    claim_spec jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT anchors_claim_type_check CHECK ((claim_type = ANY (ARRAY['observed'::text, 'flag'::text, 'answer'::text]))),
    CONSTRAINT anchors_hidden_not_answer_check CHECK (((visibility = 'listed'::text) OR (claim_type <> 'answer'::text))),
    CONSTRAINT anchors_hidden_reveal_reason_check CHECK (((visibility = 'listed'::text) OR ((reveal_reason IS NOT NULL) AND (btrim(reveal_reason) <> ''::text)))),
    CONSTRAINT anchors_root_matches_source_check CHECK (((source_anchor_id IS NULL) = (root_anchor_id = id))),
    CONSTRAINT anchors_source_not_self_check CHECK ((source_anchor_id <> id)),
    CONSTRAINT anchors_version_check CHECK ((version >= 1)),
    CONSTRAINT anchors_visibility_check CHECK ((visibility = ANY (ARRAY['listed'::text, 'hidden_until_earned'::text, 'hidden_until_debrief'::text])))
);


--
-- Name: cves; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.cves (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    cve_id text NOT NULL,
    cvss_score double precision,
    cvss_vector text,
    summary text,
    source_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    cvss_v3_1_score double precision,
    cvss_v3_1_vector text,
    cvss_v3_1_severity text,
    cvss_v4_0_score double precision,
    cvss_v4_0_vector text,
    cvss_v4_0_severity text
);


--
-- Name: dimensions; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.dimensions (
    key text NOT NULL,
    name text NOT NULL,
    description text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: event_teams; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.event_teams (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    event_id uuid NOT NULL,
    team_id uuid NOT NULL,
    status text DEFAULT 'enrolled'::text NOT NULL,
    seed integer,
    bracket_position integer,
    joined_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT event_teams_status_check CHECK ((status = ANY (ARRAY['enrolled'::text, 'withdrawn'::text])))
);


--
-- Name: events; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    description text,
    start_time timestamp with time zone,
    end_time timestamp with time zone,
    phase text,
    created_at timestamp with time zone DEFAULT now(),
    mitre_technique_id uuid,
    mitre_tactic_id uuid,
    is_active boolean DEFAULT false,
    org_id uuid,
    CONSTRAINT events_phase_check CHECK ((phase = ANY (ARRAY['PreReg'::text, 'Reg'::text, 'Prep'::text, 'Active'::text, 'Pause'::text, 'Reporting'::text, 'Archive'::text])))
);


--
-- Name: COLUMN events.mitre_technique_id; Type: COMMENT; Schema: forgerange; Owner: -
--

COMMENT ON COLUMN forgerange.events.mitre_technique_id IS 'MITRE ATT&CK technique reflected by this event';


--
-- Name: COLUMN events.mitre_tactic_id; Type: COMMENT; Schema: forgerange; Owner: -
--

COMMENT ON COLUMN forgerange.events.mitre_tactic_id IS 'MITRE ATT&CK tactic reflected by this event';


--
-- Name: events_log; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.events_log (
    id uuid NOT NULL,
    user_id uuid,
    team_id uuid,
    event_id uuid,
    anchor_id uuid,
    action text,
    score_delta integer NOT NULL,
    evidence text,
    "timestamp" timestamp without time zone NOT NULL
);


--
-- Name: evidence_events; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.evidence_events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    occurred_at timestamp with time zone DEFAULT now() NOT NULL,
    actor_type forgerange.evidence_actor_type NOT NULL,
    actor_id uuid,
    verb text NOT NULL,
    object_type text NOT NULL,
    object_id text,
    objective_id uuid,
    skill_id uuid,
    target_instance_id uuid,
    context_json jsonb,
    result_json jsonb,
    evidence_json jsonb,
    sensitivity text DEFAULT 'low'::text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    sensor_id uuid
);


--
-- Name: evidence_records; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.evidence_records (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    participant_id uuid NOT NULL,
    experience_id uuid NOT NULL,
    target_instance_id uuid,
    experience_assignment_id uuid,
    lrs_statement_id uuid NOT NULL,
    verb_iri text NOT NULL,
    object_iri text NOT NULL,
    statement_timestamp timestamp with time zone NOT NULL,
    lrs_stored_at timestamp with time zone NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    raw_statement jsonb NOT NULL,
    source text DEFAULT 'forgerange'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    sensor_id uuid,
    CONSTRAINT evidence_records_no_mutation CHECK ((jsonb_typeof(raw_statement) = 'object'::text))
);


--
-- Name: experience_assignments; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_assignments (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    experience_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    target_instance_id uuid NOT NULL,
    permission text DEFAULT 'owner'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT experience_assignments_permission_check CHECK ((permission = ANY (ARRAY['owner'::text, 'rw'::text, 'ro'::text, 'attack-only'::text, 'observe'::text])))
);


--
-- Name: experience_dimensions; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_dimensions (
    experience_id uuid NOT NULL,
    dimension_key text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    expected_confidence_min double precision,
    notes text
);


--
-- Name: experience_frameworks; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_frameworks (
    experience_id uuid NOT NULL,
    framework_id uuid NOT NULL,
    is_primary boolean DEFAULT false NOT NULL,
    notes text
);


--
-- Name: experience_lifecycle_transitions; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_lifecycle_transitions (
    id uuid NOT NULL,
    experience_id uuid NOT NULL,
    from_state text NOT NULL,
    to_state text NOT NULL,
    actor_user_id uuid NOT NULL,
    actor_org_id uuid NOT NULL,
    reason text,
    request_id uuid,
    occurred_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: experience_mode_overlays; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_mode_overlays (
    experience_id uuid NOT NULL,
    mode_overlay_id uuid NOT NULL,
    is_default boolean DEFAULT false NOT NULL
);


--
-- Name: experience_objectives; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_objectives (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    experience_id uuid NOT NULL,
    objective_id uuid NOT NULL,
    sequence_order integer,
    is_required boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: experience_participants; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_participants (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    experience_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    role text DEFAULT 'player'::text NOT NULL,
    joined_at timestamp with time zone DEFAULT now() NOT NULL,
    left_at timestamp with time zone,
    assigned_perspective text,
    assigned_level text,
    assigned_by uuid,
    assigned_at timestamp with time zone,
    CONSTRAINT experience_participants_assigned_level_check CHECK (((assigned_level IS NULL) OR (assigned_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])))),
    CONSTRAINT experience_participants_role_check CHECK ((role = ANY (ARRAY['player'::text, 'observer'::text, 'gm'::text, 'instructor'::text])))
);


--
-- Name: experience_required_sensors; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_required_sensors (
    experience_id uuid NOT NULL,
    sensor_id uuid NOT NULL,
    dimension_key text,
    anchor_id uuid,
    required boolean DEFAULT true NOT NULL,
    notes text
);


--
-- Name: experience_sessions; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experience_sessions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    experience_id uuid NOT NULL,
    participant_id uuid NOT NULL,
    state text NOT NULL,
    proxmox_node_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    started_at timestamp with time zone,
    ended_at timestamp with time zone,
    queue_claimed_at timestamp with time zone,
    perspective text,
    framing_source text,
    framing_assigned_by uuid,
    dreyfus_level text,
    instruction_level smallint,
    environment_level smallint,
    framing jsonb,
    framing_hash text,
    CONSTRAINT experience_sessions_dreyfus_level_check CHECK (((dreyfus_level IS NULL) OR (dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])))),
    CONSTRAINT experience_sessions_framing_complete_check CHECK ((((dreyfus_level IS NULL) AND (instruction_level IS NULL) AND (environment_level IS NULL) AND (perspective IS NULL) AND (framing_source IS NULL) AND (framing IS NULL) AND (framing_hash IS NULL)) OR ((dreyfus_level IS NOT NULL) AND (instruction_level IS NOT NULL) AND (environment_level IS NOT NULL) AND (perspective IS NOT NULL) AND (framing_source IS NOT NULL) AND (framing IS NOT NULL) AND (framing_hash IS NOT NULL)))),
    CONSTRAINT experience_sessions_framing_levels_check CHECK ((((instruction_level IS NULL) OR ((instruction_level >= 1) AND (instruction_level <= 5))) AND ((environment_level IS NULL) OR ((environment_level >= 1) AND (environment_level <= 5))))),
    CONSTRAINT experience_sessions_framing_source_check CHECK (((framing_source IS NULL) OR (framing_source = ANY (ARRAY['chosen'::text, 'assigned'::text])))),
    CONSTRAINT experience_sessions_state_check CHECK ((state = ANY (ARRAY['queued'::text, 'starting'::text, 'running'::text, 'stopping'::text, 'stopped'::text, 'error'::text])))
);


--
-- Name: experiences; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.experiences (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    type text NOT NULL,
    name text NOT NULL,
    description text,
    visibility text DEFAULT 'private'::text NOT NULL,
    always_on boolean DEFAULT false NOT NULL,
    start_time timestamp with time zone,
    end_time timestamp with time zone,
    recurrence text,
    max_participants integer,
    org_id uuid,
    scoring_profile_id uuid,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    lifecycle_state text DEFAULT 'draft'::text NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    supersedes_experience_id uuid,
    published_at timestamp with time zone,
    event_id uuid,
    CONSTRAINT experiences_lifecycle_state_check CHECK ((lifecycle_state = ANY (ARRAY['draft'::text, 'measurable'::text, 'publishable'::text, 'operational'::text, 'archived'::text]))),
    CONSTRAINT experiences_type_check CHECK ((type = ANY (ARRAY['learn'::text, 'practice'::text, 'assess'::text, 'compete'::text, 'sandbox'::text, 'world'::text]))),
    CONSTRAINT experiences_visibility_check CHECK ((visibility = ANY (ARRAY['private'::text, 'org'::text, 'public'::text])))
);


--
-- Name: frameworks; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.frameworks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    key text NOT NULL,
    name text NOT NULL,
    type text NOT NULL,
    version text,
    source_uri text,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    description text,
    CONSTRAINT frameworks_type_check CHECK ((type = ANY (ARRAY['mitre'::text, 'pps'::text, 'research'::text, 'fictional'::text, 'custom'::text])))
);


--
-- Name: ics_metadata; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.ics_metadata (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    ics_type text NOT NULL,
    address text,
    unit_id integer,
    register integer,
    data_type text,
    metadata_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: industries; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.industries (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: mode_overlays; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.mode_overlays (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    dreyfus_level forgerange.dreyfus_level NOT NULL,
    instruction_policy jsonb,
    hint_policy jsonb,
    exposure_policy jsonb,
    telemetry_policy jsonb,
    evaluation_policy jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: network_bridges; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.network_bridges (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    proxmox_node_id uuid NOT NULL,
    name text NOT NULL,
    state text NOT NULL,
    allocated_session_id uuid,
    CONSTRAINT network_bridges_state_check CHECK ((state = ANY (ARRAY['available'::text, 'allocated'::text])))
);


--
-- Name: objective_edges; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.objective_edges (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    from_objective_id uuid NOT NULL,
    to_objective_id uuid NOT NULL,
    required_dreyfus_level forgerange.dreyfus_level,
    min_confidence numeric,
    min_stability numeric,
    rationale text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT objective_edges_min_confidence_check CHECK (((min_confidence >= (0)::numeric) AND (min_confidence <= (1)::numeric))),
    CONSTRAINT objective_edges_min_stability_check CHECK (((min_stability >= (0)::numeric) AND (min_stability <= (1)::numeric)))
);


--
-- Name: objective_skill_map; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.objective_skill_map (
    objective_id uuid NOT NULL,
    skill_id uuid NOT NULL,
    weight numeric(4,3) DEFAULT 1.000 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT chk_objective_skill_weight CHECK (((weight >= 0.0) AND (weight <= 1.0)))
);


--
-- Name: objectives; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.objectives (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    title text NOT NULL,
    statement text NOT NULL,
    default_dreyfus_level forgerange.dreyfus_level,
    success_criteria_json jsonb,
    evidence_requirements_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: organizations; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.organizations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: participants; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.participants (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    type text NOT NULL,
    user_id uuid,
    team_id uuid,
    org_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT participants_type_check CHECK ((type = ANY (ARRAY['user'::text, 'team'::text, 'org-npc'::text])))
);


--
-- Name: proxmox_guest_marks; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.proxmox_guest_marks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    node_id uuid NOT NULL,
    vmid integer NOT NULL,
    purpose text NOT NULL,
    group_name text,
    note text,
    name_when_marked text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT proxmox_guest_marks_purpose_check CHECK ((purpose = ANY (ARRAY['platform'::text, 'development'::text, 'city'::text])))
);


--
-- Name: proxmox_nodes; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.proxmox_nodes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text,
    ip_address inet NOT NULL,
    api_url text NOT NULL,
    username text NOT NULL,
    password_encrypted text NOT NULL,
    status text DEFAULT 'unknown'::text,
    last_checked timestamp with time zone,
    created_at timestamp with time zone DEFAULT now(),
    max_concurrent_sessions integer DEFAULT 6 NOT NULL,
    tls_fingerprint text,
    CONSTRAINT proxmox_nodes_tls_fingerprint_check CHECK (((tls_fingerprint IS NULL) OR (tls_fingerprint ~ '^([0-9A-F]{2}:){31}[0-9A-F]{2}$'::text)))
);


--
-- Name: proxmox_target_metadata; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.proxmox_target_metadata (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    last_refresh timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    proxmox_vm_id uuid,
    CONSTRAINT proxmox_target_metadata_requires_vm CHECK ((proxmox_vm_id IS NOT NULL)),
    CONSTRAINT proxmox_target_requires_vm CHECK ((proxmox_vm_id IS NOT NULL))
);


--
-- Name: proxmox_vms; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.proxmox_vms (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    node_id uuid NOT NULL,
    vm_id integer,
    ct_id integer,
    vm_type text NOT NULL,
    name text,
    hostname text,
    role text DEFAULT 'unclassified'::text NOT NULL,
    power_state text,
    is_managed boolean DEFAULT false NOT NULL,
    ip_addresses inet[],
    mac_addresses text[],
    last_seen timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT proxmox_vms_role_check CHECK ((role = ANY (ARRAY['unclassified'::text, 'infrastructure'::text, 'participant'::text, 'target'::text, 'sensor'::text]))),
    CONSTRAINT proxmox_vms_vm_type_check CHECK ((vm_type = ANY (ARRAY['qemu'::text, 'lxc'::text])))
);


--
-- Name: remediation_rules; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.remediation_rules (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    skill_id uuid NOT NULL,
    dreyfus_level forgerange.dreyfus_level NOT NULL,
    recommended_action text NOT NULL,
    target_objective_id uuid,
    rationale text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: schema_migrations; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.schema_migrations (
    filename text NOT NULL,
    applied_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: sensor_dimension_support; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.sensor_dimension_support (
    sensor_id uuid NOT NULL,
    dimension_key text NOT NULL,
    role text NOT NULL,
    confidence_ceiling double precision NOT NULL,
    assumptions_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT sensor_dimension_role_check CHECK ((role = ANY (ARRAY['primary'::text, 'secondary'::text, 'augmenting'::text])))
);


--
-- Name: sensors; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.sensors (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    key text NOT NULL,
    type text NOT NULL,
    display_name text NOT NULL,
    version text,
    emits_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    limitations_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT sensors_type_check CHECK ((type = ANY (ARRAY['hypervisor'::text, 'network'::text, 'host'::text, 'ids'::text, 'physical'::text, 'custom'::text])))
);


--
-- Name: service_heartbeats; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.service_heartbeats (
    service text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    last_beat timestamp with time zone NOT NULL,
    interval_s integer NOT NULL,
    host text,
    pid integer,
    detail jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: services; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.services (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    protocol text NOT NULL,
    default_port integer,
    description text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: session_anchor_flags; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.session_anchor_flags (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    session_id uuid NOT NULL,
    anchor_id uuid NOT NULL,
    flag text NOT NULL,
    issued_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: session_events; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.session_events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    session_id uuid NOT NULL,
    event_type text NOT NULL,
    actor_type text,
    occurred_at timestamp with time zone DEFAULT now() NOT NULL,
    metadata_json jsonb,
    CONSTRAINT session_events_actor_type_check CHECK (((actor_type IS NULL) OR (actor_type = ANY (ARRAY['participant'::text, 'instructor'::text, 'timeout'::text, 'system'::text])))),
    CONSTRAINT session_events_event_type_check CHECK ((event_type = ANY (ARRAY['started'::text, 'provisioned'::text, 'marked_done'::text, 'stopped'::text, 'error'::text, 'guest_ready'::text, 'guest_not_ready'::text, 'transform_applied'::text, 'transform_failed'::text, 'framing_applied'::text])))
);


--
-- Name: session_vm_allocations; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.session_vm_allocations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    session_id uuid NOT NULL,
    proxmox_vm_id uuid NOT NULL,
    role text NOT NULL,
    template_name text NOT NULL,
    bridge_name text NOT NULL,
    assigned_ip inet,
    hostname text,
    provision_state text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT session_vm_allocations_provision_state_check CHECK ((provision_state = ANY (ARRAY['planned'::text, 'cloning'::text, 'configured'::text, 'starting'::text, 'running'::text, 'stopping'::text, 'stopped'::text, 'destroyed'::text, 'error'::text]))),
    CONSTRAINT session_vm_allocations_role_check CHECK ((role = ANY (ARRAY['participant'::text, 'target'::text, 'sensor'::text])))
);


--
-- Name: skill_assertions; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skill_assertions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    participant_id uuid NOT NULL,
    skill_id uuid NOT NULL,
    dreyfus_level text NOT NULL,
    asserted_at timestamp with time zone DEFAULT now() NOT NULL,
    basis text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT skill_assertions_dreyfus_level_check CHECK ((dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text])))
);


--
-- Name: skill_assessment_view; Type: VIEW; Schema: forgerange; Owner: -
--

CREATE VIEW forgerange.skill_assessment_view AS
 SELECT actor_id AS user_id,
    skill_id,
    round(avg((
        CASE
            WHEN ((result_json ->> 'success'::text))::boolean THEN 1.0
            ELSE 0.0
        END * GREATEST(0.0, (1.0 - ((COALESCE(((result_json ->> 'hints_used'::text))::integer, 0))::numeric * 0.2))))), 3) AS proficiency,
    round(LEAST(1.0, ((count(*))::numeric / 5.0)), 3) AS confidence,
    round(
        CASE
            WHEN (stddev(
            CASE
                WHEN ((result_json ->> 'success'::text))::boolean THEN 1.0
                ELSE 0.0
            END) IS NULL) THEN 0.0
            ELSE GREATEST(0.0, (1.0 - stddev(
            CASE
                WHEN ((result_json ->> 'success'::text))::boolean THEN 1.0
                ELSE 0.0
            END)))
        END, 3) AS stability,
    count(*) AS evidence_count,
    max(occurred_at) AS last_evidence_at,
        CASE
            WHEN (count(*) < 2) THEN 'novice'::text
            WHEN (count(*) < 4) THEN 'advanced_beginner'::text
            WHEN (count(*) < 6) THEN 'competent'::text
            ELSE 'proficient'::text
        END AS dreyfus_level
   FROM forgerange.evidence_events e
  WHERE ((actor_type = 'user'::forgerange.evidence_actor_type) AND (skill_id IS NOT NULL))
  GROUP BY actor_id, skill_id;


--
-- Name: skill_edges; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skill_edges (
    from_skill_id uuid NOT NULL,
    to_skill_id uuid NOT NULL,
    edge_type forgerange.skill_edge_type NOT NULL,
    weight numeric(4,3),
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: skill_nodes; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skill_nodes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    kind forgerange.skill_node_kind NOT NULL,
    code text,
    name text NOT NULL,
    description text,
    parent_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: skill_progress_state; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skill_progress_state (
    participant_id uuid NOT NULL,
    skill_id uuid NOT NULL,
    highest_eligible_level text NOT NULL,
    last_evaluated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: skill_rules; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skill_rules (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    skill_id uuid NOT NULL,
    dreyfus_level text NOT NULL,
    rule_type text NOT NULL,
    rule_definition jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT skill_rules_dreyfus_level_check CHECK ((dreyfus_level = ANY (ARRAY['novice'::text, 'advanced_beginner'::text, 'competent'::text, 'proficient'::text, 'expert'::text]))),
    CONSTRAINT skill_rules_rule_type_check CHECK ((rule_type = ANY (ARRAY['threshold'::text, 'pattern'::text])))
);


--
-- Name: skills; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.skills (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    key text NOT NULL,
    name text NOT NULL,
    description text,
    framework text NOT NULL,
    domain text NOT NULL,
    technique_id text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: target_cves; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_cves (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    cve_id uuid NOT NULL,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: target_industries; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_industries (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    industry_id uuid NOT NULL
);


--
-- Name: target_instances; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_instances (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    experience_id uuid,
    participant_id uuid,
    ip_address inet,
    hostname text,
    infra_ref text,
    state text DEFAULT 'pending'::text NOT NULL,
    is_persistent boolean DEFAULT false NOT NULL,
    reset_policy text DEFAULT 'never'::text NOT NULL,
    last_reset_at timestamp with time zone,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    destroyed_at timestamp with time zone,
    CONSTRAINT target_instances_reset_policy_check CHECK ((reset_policy = ANY (ARRAY['never'::text, 'daily'::text, 'on-experience-end'::text, 'on-demand'::text]))),
    CONSTRAINT target_instances_state_check CHECK ((state = ANY (ARRAY['pending'::text, 'running'::text, 'stopped'::text, 'error'::text])))
);


--
-- Name: target_mitre; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_mitre (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    tactic_id text NOT NULL,
    technique_id text NOT NULL,
    subtechnique_id text,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: target_scoring; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_scoring (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    base_points integer DEFAULT 100 NOT NULL,
    first_blood_bonus integer DEFAULT 50 NOT NULL,
    flag_regex text,
    dynamic_flag_url text,
    metadata_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: target_services; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_services (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    target_id uuid NOT NULL,
    service_id uuid NOT NULL,
    port integer,
    metadata_json jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: target_templates; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.target_templates (
    id uuid NOT NULL,
    name text NOT NULL,
    description text,
    category character varying NOT NULL,
    base_image_ref text,
    default_settings json NOT NULL,
    industry_ids json NOT NULL,
    service_ids json NOT NULL,
    mitre_technique_ids json NOT NULL,
    created_at timestamp without time zone NOT NULL
);


--
-- Name: targets; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.targets (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    description text,
    target_type text NOT NULL,
    latitude double precision,
    longitude double precision,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    org_id uuid
);


--
-- Name: team_members; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.team_members (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    team_id uuid NOT NULL,
    user_id uuid NOT NULL,
    team_role_id integer,
    joined_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: team_roles; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.team_roles (
    id integer NOT NULL,
    name text NOT NULL,
    description text
);


--
-- Name: team_roles_id_seq; Type: SEQUENCE; Schema: forgerange; Owner: -
--

CREATE SEQUENCE forgerange.team_roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: team_roles_id_seq; Type: SEQUENCE OWNED BY; Schema: forgerange; Owner: -
--

ALTER SEQUENCE forgerange.team_roles_id_seq OWNED BY forgerange.team_roles.id;


--
-- Name: teams; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.teams (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    org_id uuid,
    logo_url text,
    color text
);


--
-- Name: users; Type: TABLE; Schema: forgerange; Owner: -
--

CREATE TABLE forgerange.users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    username text NOT NULL,
    email text,
    password_hash text,
    role text DEFAULT 'player'::text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    org_id uuid,
    avatar_variant character varying,
    avatar_color text,
    platform_roles text[] DEFAULT ARRAY['player'::text],
    CONSTRAINT users_role_check CHECK ((role = ANY (ARRAY['observer'::text, 'player'::text, 'instructor'::text, 'admin'::text, 'super_admin'::text])))
);


--
-- Name: anchors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.anchors (
    id uuid NOT NULL,
    event_id uuid NOT NULL,
    target_id uuid NOT NULL,
    name character varying(128) NOT NULL,
    description text NOT NULL,
    cvss double precision NOT NULL,
    mitre_stage character varying(64) NOT NULL,
    dreyfus_level character varying(32) NOT NULL,
    created_at timestamp without time zone NOT NULL,
    mitre_technique_id uuid,
    mitre_tactic_id uuid
);


--
-- Name: COLUMN anchors.mitre_technique_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.anchors.mitre_technique_id IS 'MITRE ATT&CK technique (T####) tied to this anchor/flag';


--
-- Name: COLUMN anchors.mitre_tactic_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.anchors.mitre_tactic_id IS 'MITRE ATT&CK tactic (TA####) tied to this anchor/flag';


--
-- Name: captures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.captures (
    id uuid NOT NULL,
    anchor_id uuid NOT NULL,
    user_id uuid NOT NULL,
    team_id uuid NOT NULL,
    captured_at timestamp without time zone NOT NULL,
    score double precision NOT NULL,
    time_spent_ms integer NOT NULL,
    posted_to_lrs boolean NOT NULL
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    id uuid NOT NULL,
    title character varying(128) NOT NULL,
    description text NOT NULL,
    organizer character varying(128) NOT NULL,
    theme character varying(64) NOT NULL,
    phase public.eventphase NOT NULL,
    start_time timestamp without time zone NOT NULL,
    end_time timestamp without time zone NOT NULL,
    created_at timestamp without time zone NOT NULL
);


--
-- Name: lrs_connections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.lrs_connections (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    world_key text NOT NULL,
    base_url text NOT NULL,
    auth_type text NOT NULL,
    client_id text,
    client_secret text,
    active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT lrs_connections_auth_type_check CHECK ((auth_type = ANY (ARRAY['basic'::text, 'bearer'::text, 'oauth2'::text])))
);


--
-- Name: targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.targets (
    id uuid NOT NULL,
    event_id uuid NOT NULL,
    hostname character varying(128) NOT NULL,
    ip inet NOT NULL,
    os character varying(64) NOT NULL,
    cvss double precision NOT NULL,
    cve character varying(64) NOT NULL,
    category character varying(64) NOT NULL,
    created_at timestamp without time zone NOT NULL,
    mitre_technique_id uuid,
    mitre_tactic_id uuid,
    cve_id text,
    cvss_score numeric(3,1),
    exploit_available boolean DEFAULT false
);


--
-- Name: COLUMN targets.mitre_technique_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.targets.mitre_technique_id IS 'MITRE ATT&CK technique (T####) associated with this target';


--
-- Name: COLUMN targets.mitre_tactic_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.targets.mitre_tactic_id IS 'MITRE ATT&CK tactic (TA####) associated with this target';


--
-- Name: team_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.team_members (
    id integer NOT NULL,
    team_id uuid NOT NULL,
    user_id uuid NOT NULL,
    role_in_team character varying(64) NOT NULL,
    joined_at timestamp without time zone NOT NULL
);


--
-- Name: team_members_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.team_members_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: team_members_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.team_members_id_seq OWNED BY public.team_members.id;


--
-- Name: teams; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teams (
    id uuid NOT NULL,
    name character varying(128) NOT NULL,
    invite_code character varying(32) NOT NULL,
    created_at timestamp without time zone NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    handle character varying(64) NOT NULL,
    first_name character varying(64),
    last_name character varying(64),
    email character varying(120),
    password_hash character varying(256) NOT NULL,
    role public.roletype NOT NULL,
    created_at timestamp without time zone NOT NULL
);


--
-- Name: v_attack_mapping; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.v_attack_mapping AS
 SELECT t.id AS target_id,
    t.hostname,
    tt.external_id AS technique,
    tt.name AS technique_name,
    ta.external_id AS tactic,
    ta.name AS tactic_name
   FROM ((public.targets t
     LEFT JOIN mitre.attack_techniques tt ON ((t.mitre_technique_id = tt.id)))
     LEFT JOIN mitre.attack_tactics ta ON ((t.mitre_tactic_id = ta.id)));


--
-- Name: VIEW v_attack_mapping; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON VIEW public.v_attack_mapping IS 'Human-readable mapping between ForgeRange targets and MITRE ATT&CK phases';


--
-- Name: xapi_activities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.xapi_activities (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    profile_id uuid NOT NULL,
    iri text NOT NULL,
    type text NOT NULL,
    canonical_name text NOT NULL
);


--
-- Name: xapi_extensions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.xapi_extensions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    profile_id uuid NOT NULL,
    iri text NOT NULL,
    key text NOT NULL,
    value_type text NOT NULL
);


--
-- Name: xapi_profile; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.xapi_profile (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    version text NOT NULL,
    status text DEFAULT 'active'::text,
    created_at timestamp with time zone DEFAULT now(),
    CONSTRAINT xapi_profile_status_check CHECK ((status = ANY (ARRAY['active'::text, 'deprecated'::text])))
);


--
-- Name: xapi_verbs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.xapi_verbs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    profile_id uuid NOT NULL,
    iri text NOT NULL,
    canonical_name text NOT NULL
);


--
-- Name: xapi_dlq; Type: TABLE; Schema: purser; Owner: -
--

CREATE TABLE purser.xapi_dlq (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    statement_id uuid,
    event_id uuid,
    payload jsonb,
    error text,
    retried integer DEFAULT 0,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: xapi_mapping_anchor; Type: TABLE; Schema: purser; Owner: -
--

CREATE TABLE purser.xapi_mapping_anchor (
    anchor_type text NOT NULL,
    activity_id uuid NOT NULL,
    context_extension_ids uuid[] DEFAULT '{}'::uuid[]
);


--
-- Name: xapi_mapping_event; Type: TABLE; Schema: purser; Owner: -
--

CREATE TABLE purser.xapi_mapping_event (
    event_type text NOT NULL,
    verb_id uuid NOT NULL,
    activity_id uuid NOT NULL,
    result_extension_ids uuid[] DEFAULT '{}'::uuid[],
    context_extension_ids uuid[] DEFAULT '{}'::uuid[]
);


--
-- Name: team_roles id; Type: DEFAULT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_roles ALTER COLUMN id SET DEFAULT nextval('forgerange.team_roles_id_seq'::regclass);


--
-- Name: team_members id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.team_members ALTER COLUMN id SET DEFAULT nextval('public.team_members_id_seq'::regclass);


--
-- Name: anchor_award_proposals anchor_award_proposals_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_award_proposals
    ADD CONSTRAINT anchor_award_proposals_pkey PRIMARY KEY (id);


--
-- Name: anchor_awards anchor_awards_anchor_id_participant_id_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_awards
    ADD CONSTRAINT anchor_awards_anchor_id_participant_id_key UNIQUE (anchor_id, participant_id);


--
-- Name: anchor_awards anchor_awards_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_awards
    ADD CONSTRAINT anchor_awards_pkey PRIMARY KEY (id);


--
-- Name: anchor_claims anchor_claims_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_pkey PRIMARY KEY (id);


--
-- Name: anchor_context_requirements anchor_context_requirements_anchor_id_skill_id_dreyfus_leve_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_context_requirements
    ADD CONSTRAINT anchor_context_requirements_anchor_id_skill_id_dreyfus_leve_key UNIQUE (anchor_id, skill_id, dreyfus_level);


--
-- Name: anchor_context_requirements anchor_context_requirements_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_context_requirements
    ADD CONSTRAINT anchor_context_requirements_pkey PRIMARY KEY (id);


--
-- Name: anchor_rules anchor_rules_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_rules
    ADD CONSTRAINT anchor_rules_pkey PRIMARY KEY (id);


--
-- Name: anchors anchors_pkey1; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_pkey1 PRIMARY KEY (id);


--
-- Name: cves cves_cve_id_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.cves
    ADD CONSTRAINT cves_cve_id_key UNIQUE (cve_id);


--
-- Name: cves cves_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.cves
    ADD CONSTRAINT cves_pkey PRIMARY KEY (id);


--
-- Name: dimensions dimensions_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.dimensions
    ADD CONSTRAINT dimensions_pkey PRIMARY KEY (key);


--
-- Name: event_teams event_teams_event_team_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.event_teams
    ADD CONSTRAINT event_teams_event_team_key UNIQUE (event_id, team_id);


--
-- Name: event_teams event_teams_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.event_teams
    ADD CONSTRAINT event_teams_pkey PRIMARY KEY (id);


--
-- Name: events_log events_log_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events_log
    ADD CONSTRAINT events_log_pkey PRIMARY KEY (id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (id);


--
-- Name: evidence_events evidence_events_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_events
    ADD CONSTRAINT evidence_events_pkey PRIMARY KEY (id);


--
-- Name: evidence_records evidence_records_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_pkey PRIMARY KEY (id);


--
-- Name: experience_assignments experience_assignments_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_assignments
    ADD CONSTRAINT experience_assignments_pkey PRIMARY KEY (id);


--
-- Name: experience_dimensions experience_dimensions_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_dimensions
    ADD CONSTRAINT experience_dimensions_pkey PRIMARY KEY (experience_id, dimension_key);


--
-- Name: experience_frameworks experience_frameworks_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_frameworks
    ADD CONSTRAINT experience_frameworks_pkey PRIMARY KEY (experience_id, framework_id);


--
-- Name: experience_lifecycle_transitions experience_lifecycle_transitions_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_lifecycle_transitions
    ADD CONSTRAINT experience_lifecycle_transitions_pkey PRIMARY KEY (id);


--
-- Name: experience_mode_overlays experience_mode_overlays_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_mode_overlays
    ADD CONSTRAINT experience_mode_overlays_pkey PRIMARY KEY (experience_id, mode_overlay_id);


--
-- Name: experience_objectives experience_objectives_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_objectives
    ADD CONSTRAINT experience_objectives_pkey PRIMARY KEY (id);


--
-- Name: experience_objectives experience_objectives_unique; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_objectives
    ADD CONSTRAINT experience_objectives_unique UNIQUE (experience_id, objective_id);


--
-- Name: experience_participants experience_participants_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_participants
    ADD CONSTRAINT experience_participants_pkey PRIMARY KEY (id);


--
-- Name: experience_required_sensors experience_required_sensors_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_required_sensors
    ADD CONSTRAINT experience_required_sensors_pkey PRIMARY KEY (experience_id, sensor_id);


--
-- Name: experience_sessions experience_sessions_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_pkey PRIMARY KEY (id);


--
-- Name: experiences experiences_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experiences
    ADD CONSTRAINT experiences_pkey PRIMARY KEY (id);


--
-- Name: frameworks frameworks_key_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.frameworks
    ADD CONSTRAINT frameworks_key_key UNIQUE (key);


--
-- Name: frameworks frameworks_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.frameworks
    ADD CONSTRAINT frameworks_pkey PRIMARY KEY (id);


--
-- Name: ics_metadata ics_metadata_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.ics_metadata
    ADD CONSTRAINT ics_metadata_pkey PRIMARY KEY (id);


--
-- Name: ics_metadata ics_metadata_target_id_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.ics_metadata
    ADD CONSTRAINT ics_metadata_target_id_key UNIQUE (target_id);


--
-- Name: industries industries_name_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.industries
    ADD CONSTRAINT industries_name_key UNIQUE (name);


--
-- Name: industries industries_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.industries
    ADD CONSTRAINT industries_pkey PRIMARY KEY (id);


--
-- Name: mode_overlays mode_overlays_dreyfus_level_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.mode_overlays
    ADD CONSTRAINT mode_overlays_dreyfus_level_key UNIQUE (dreyfus_level);


--
-- Name: mode_overlays mode_overlays_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.mode_overlays
    ADD CONSTRAINT mode_overlays_pkey PRIMARY KEY (id);


--
-- Name: network_bridges network_bridges_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.network_bridges
    ADD CONSTRAINT network_bridges_pkey PRIMARY KEY (id);


--
-- Name: objective_edges objective_edge_unique; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_edges
    ADD CONSTRAINT objective_edge_unique UNIQUE (from_objective_id, to_objective_id);


--
-- Name: objective_edges objective_edges_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_edges
    ADD CONSTRAINT objective_edges_pkey PRIMARY KEY (id);


--
-- Name: objective_skill_map objective_skill_map_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_skill_map
    ADD CONSTRAINT objective_skill_map_pkey PRIMARY KEY (objective_id, skill_id);


--
-- Name: objectives objectives_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objectives
    ADD CONSTRAINT objectives_pkey PRIMARY KEY (id);


--
-- Name: organizations organizations_name_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.organizations
    ADD CONSTRAINT organizations_name_key UNIQUE (name);


--
-- Name: organizations organizations_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.organizations
    ADD CONSTRAINT organizations_pkey PRIMARY KEY (id);


--
-- Name: participants participants_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.participants
    ADD CONSTRAINT participants_pkey PRIMARY KEY (id);


--
-- Name: proxmox_guest_marks proxmox_guest_marks_node_vmid_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_guest_marks
    ADD CONSTRAINT proxmox_guest_marks_node_vmid_key UNIQUE (node_id, vmid);


--
-- Name: proxmox_guest_marks proxmox_guest_marks_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_guest_marks
    ADD CONSTRAINT proxmox_guest_marks_pkey PRIMARY KEY (id);


--
-- Name: proxmox_nodes proxmox_nodes_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_nodes
    ADD CONSTRAINT proxmox_nodes_pkey PRIMARY KEY (id);


--
-- Name: proxmox_target_metadata proxmox_target_metadata_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_target_metadata
    ADD CONSTRAINT proxmox_target_metadata_pkey PRIMARY KEY (id);


--
-- Name: proxmox_target_metadata proxmox_target_metadata_target_id_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_target_metadata
    ADD CONSTRAINT proxmox_target_metadata_target_id_key UNIQUE (target_id);


--
-- Name: proxmox_vms proxmox_vms_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_vms
    ADD CONSTRAINT proxmox_vms_pkey PRIMARY KEY (id);


--
-- Name: proxmox_vms proxmox_vms_unique_identity; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_vms
    ADD CONSTRAINT proxmox_vms_unique_identity UNIQUE (node_id, vm_id, ct_id);


--
-- Name: remediation_rules remediation_rules_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.remediation_rules
    ADD CONSTRAINT remediation_rules_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (filename);


--
-- Name: sensor_dimension_support sensor_dimension_support_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.sensor_dimension_support
    ADD CONSTRAINT sensor_dimension_support_pkey PRIMARY KEY (sensor_id, dimension_key);


--
-- Name: sensors sensors_key_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.sensors
    ADD CONSTRAINT sensors_key_key UNIQUE (key);


--
-- Name: sensors sensors_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.sensors
    ADD CONSTRAINT sensors_pkey PRIMARY KEY (id);


--
-- Name: service_heartbeats service_heartbeats_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.service_heartbeats
    ADD CONSTRAINT service_heartbeats_pkey PRIMARY KEY (service);


--
-- Name: services services_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.services
    ADD CONSTRAINT services_pkey PRIMARY KEY (id);


--
-- Name: session_anchor_flags session_anchor_flags_flag_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_anchor_flags
    ADD CONSTRAINT session_anchor_flags_flag_key UNIQUE (flag);


--
-- Name: session_anchor_flags session_anchor_flags_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_anchor_flags
    ADD CONSTRAINT session_anchor_flags_pkey PRIMARY KEY (id);


--
-- Name: session_anchor_flags session_anchor_flags_session_anchor_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_anchor_flags
    ADD CONSTRAINT session_anchor_flags_session_anchor_key UNIQUE (session_id, anchor_id);


--
-- Name: session_events session_events_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_events
    ADD CONSTRAINT session_events_pkey PRIMARY KEY (id);


--
-- Name: session_vm_allocations session_vm_allocations_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_vm_allocations
    ADD CONSTRAINT session_vm_allocations_pkey PRIMARY KEY (id);


--
-- Name: skill_assertions skill_assertions_participant_id_skill_id_dreyfus_level_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_assertions
    ADD CONSTRAINT skill_assertions_participant_id_skill_id_dreyfus_level_key UNIQUE (participant_id, skill_id, dreyfus_level);


--
-- Name: skill_assertions skill_assertions_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_assertions
    ADD CONSTRAINT skill_assertions_pkey PRIMARY KEY (id);


--
-- Name: skill_edges skill_edges_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_edges
    ADD CONSTRAINT skill_edges_pkey PRIMARY KEY (from_skill_id, to_skill_id, edge_type);


--
-- Name: skill_nodes skill_nodes_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_nodes
    ADD CONSTRAINT skill_nodes_pkey PRIMARY KEY (id);


--
-- Name: skill_progress_state skill_progress_state_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_progress_state
    ADD CONSTRAINT skill_progress_state_pkey PRIMARY KEY (participant_id, skill_id);


--
-- Name: skill_rules skill_rules_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_rules
    ADD CONSTRAINT skill_rules_pkey PRIMARY KEY (id);


--
-- Name: skill_rules skill_rules_skill_id_dreyfus_level_rule_type_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_rules
    ADD CONSTRAINT skill_rules_skill_id_dreyfus_level_rule_type_key UNIQUE (skill_id, dreyfus_level, rule_type);


--
-- Name: skills skills_key_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skills
    ADD CONSTRAINT skills_key_key UNIQUE (key);


--
-- Name: skills skills_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skills
    ADD CONSTRAINT skills_pkey PRIMARY KEY (id);


--
-- Name: target_cves target_cves_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_cves
    ADD CONSTRAINT target_cves_pkey PRIMARY KEY (id);


--
-- Name: target_industries target_industries_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_industries
    ADD CONSTRAINT target_industries_pkey PRIMARY KEY (id);


--
-- Name: target_instances target_instances_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_instances
    ADD CONSTRAINT target_instances_pkey PRIMARY KEY (id);


--
-- Name: target_mitre target_mitre_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_mitre
    ADD CONSTRAINT target_mitre_pkey PRIMARY KEY (id);


--
-- Name: target_scoring target_scoring_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_scoring
    ADD CONSTRAINT target_scoring_pkey PRIMARY KEY (id);


--
-- Name: target_scoring target_scoring_target_id_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_scoring
    ADD CONSTRAINT target_scoring_target_id_key UNIQUE (target_id);


--
-- Name: target_services target_services_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_services
    ADD CONSTRAINT target_services_pkey PRIMARY KEY (id);


--
-- Name: target_templates target_templates_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_templates
    ADD CONSTRAINT target_templates_pkey PRIMARY KEY (id);


--
-- Name: targets targets_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.targets
    ADD CONSTRAINT targets_pkey PRIMARY KEY (id);


--
-- Name: team_members team_members_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_members
    ADD CONSTRAINT team_members_pkey PRIMARY KEY (id);


--
-- Name: team_roles team_roles_name_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_roles
    ADD CONSTRAINT team_roles_name_key UNIQUE (name);


--
-- Name: team_roles team_roles_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_roles
    ADD CONSTRAINT team_roles_pkey PRIMARY KEY (id);


--
-- Name: teams teams_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.teams
    ADD CONSTRAINT teams_pkey PRIMARY KEY (id);


--
-- Name: services uq_services_name; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.services
    ADD CONSTRAINT uq_services_name UNIQUE (name);


--
-- Name: target_cves uq_target_cve; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_cves
    ADD CONSTRAINT uq_target_cve UNIQUE (target_id, cve_id);


--
-- Name: target_industries uq_target_industry; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_industries
    ADD CONSTRAINT uq_target_industry UNIQUE (target_id, industry_id);


--
-- Name: target_services uq_target_service; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_services
    ADD CONSTRAINT uq_target_service UNIQUE (target_id, service_id, port);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: anchors anchors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anchors
    ADD CONSTRAINT anchors_pkey PRIMARY KEY (id);


--
-- Name: captures captures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.captures
    ADD CONSTRAINT captures_pkey PRIMARY KEY (id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (id);


--
-- Name: lrs_connections lrs_connections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.lrs_connections
    ADD CONSTRAINT lrs_connections_pkey PRIMARY KEY (id);


--
-- Name: targets targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.targets
    ADD CONSTRAINT targets_pkey PRIMARY KEY (id);


--
-- Name: team_members team_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT team_members_pkey PRIMARY KEY (id);


--
-- Name: teams teams_invite_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_invite_code_key UNIQUE (invite_code);


--
-- Name: teams teams_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teams
    ADD CONSTRAINT teams_pkey PRIMARY KEY (id);


--
-- Name: team_members uq_team_user; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT uq_team_user UNIQUE (team_id, user_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_handle_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_handle_key UNIQUE (handle);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: xapi_activities xapi_activities_iri_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_activities
    ADD CONSTRAINT xapi_activities_iri_key UNIQUE (iri);


--
-- Name: xapi_activities xapi_activities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_activities
    ADD CONSTRAINT xapi_activities_pkey PRIMARY KEY (id);


--
-- Name: xapi_extensions xapi_extensions_iri_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_extensions
    ADD CONSTRAINT xapi_extensions_iri_key UNIQUE (iri);


--
-- Name: xapi_extensions xapi_extensions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_extensions
    ADD CONSTRAINT xapi_extensions_pkey PRIMARY KEY (id);


--
-- Name: xapi_profile xapi_profile_name_unique; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_profile
    ADD CONSTRAINT xapi_profile_name_unique UNIQUE (name);


--
-- Name: xapi_profile xapi_profile_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_profile
    ADD CONSTRAINT xapi_profile_pkey PRIMARY KEY (id);


--
-- Name: xapi_verbs xapi_verbs_iri_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_verbs
    ADD CONSTRAINT xapi_verbs_iri_key UNIQUE (iri);


--
-- Name: xapi_verbs xapi_verbs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_verbs
    ADD CONSTRAINT xapi_verbs_pkey PRIMARY KEY (id);


--
-- Name: xapi_dlq xapi_dlq_pkey; Type: CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_dlq
    ADD CONSTRAINT xapi_dlq_pkey PRIMARY KEY (id);


--
-- Name: xapi_mapping_anchor xapi_mapping_anchor_pkey; Type: CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_mapping_anchor
    ADD CONSTRAINT xapi_mapping_anchor_pkey PRIMARY KEY (anchor_type);


--
-- Name: xapi_mapping_event xapi_mapping_event_pkey; Type: CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_mapping_event
    ADD CONSTRAINT xapi_mapping_event_pkey PRIMARY KEY (event_type);


--
-- Name: anchor_claims_contradiction_idx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX anchor_claims_contradiction_idx ON forgerange.anchor_claims USING btree (outcome) WHERE (outcome = 'contradiction'::text);


--
-- Name: anchor_claims_participant_idx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX anchor_claims_participant_idx ON forgerange.anchor_claims USING btree (participant_id, claim_type, anchor_id, created_at);


--
-- Name: anchor_claims_session_idx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX anchor_claims_session_idx ON forgerange.anchor_claims USING btree (session_id, created_at);


--
-- Name: anchors_experience_key_enabled_uidx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX anchors_experience_key_enabled_uidx ON forgerange.anchors USING btree (experience_id, key) WHERE enabled;


--
-- Name: experience_sessions_active_participant_uidx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX experience_sessions_active_participant_uidx ON forgerange.experience_sessions USING btree (participant_id) WHERE (state <> ALL (ARRAY['stopped'::text, 'error'::text]));


--
-- Name: idx_exp_assign_experience; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_exp_assign_experience ON forgerange.experience_assignments USING btree (experience_id);


--
-- Name: idx_exp_assign_participant; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_exp_assign_participant ON forgerange.experience_assignments USING btree (participant_id);


--
-- Name: idx_exp_assign_target_instance; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_exp_assign_target_instance ON forgerange.experience_assignments USING btree (target_instance_id);


--
-- Name: idx_exp_part_experience; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_exp_part_experience ON forgerange.experience_participants USING btree (experience_id);


--
-- Name: idx_exp_part_participant; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_exp_part_participant ON forgerange.experience_participants USING btree (participant_id);


--
-- Name: idx_experiences_org; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_experiences_org ON forgerange.experiences USING btree (org_id);


--
-- Name: idx_experiences_type; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_experiences_type ON forgerange.experiences USING btree (type);


--
-- Name: idx_experiences_visibility; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_experiences_visibility ON forgerange.experiences USING btree (visibility);


--
-- Name: idx_ics_metadata_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_ics_metadata_target ON forgerange.ics_metadata USING btree (target_id);


--
-- Name: idx_ics_metadata_type; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_ics_metadata_type ON forgerange.ics_metadata USING btree (ics_type);


--
-- Name: idx_proxmox_vms_ct_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_proxmox_vms_ct_id ON forgerange.proxmox_vms USING btree (ct_id);


--
-- Name: idx_proxmox_vms_node; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_proxmox_vms_node ON forgerange.proxmox_vms USING btree (node_id);


--
-- Name: idx_proxmox_vms_role; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_proxmox_vms_role ON forgerange.proxmox_vms USING btree (role);


--
-- Name: idx_proxmox_vms_vm_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_proxmox_vms_vm_id ON forgerange.proxmox_vms USING btree (vm_id);


--
-- Name: idx_session_vm_allocations_proxmox_vm; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_session_vm_allocations_proxmox_vm ON forgerange.session_vm_allocations USING btree (proxmox_vm_id);


--
-- Name: idx_session_vm_allocations_role; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_session_vm_allocations_role ON forgerange.session_vm_allocations USING btree (role);


--
-- Name: idx_session_vm_allocations_session; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_session_vm_allocations_session ON forgerange.session_vm_allocations USING btree (session_id);


--
-- Name: idx_target_cves_cve; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_cves_cve ON forgerange.target_cves USING btree (cve_id);


--
-- Name: idx_target_cves_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_cves_target ON forgerange.target_cves USING btree (target_id);


--
-- Name: idx_target_industries_industry; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_industries_industry ON forgerange.target_industries USING btree (industry_id);


--
-- Name: idx_target_industries_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_industries_target ON forgerange.target_industries USING btree (target_id);


--
-- Name: idx_target_instances_experience; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_instances_experience ON forgerange.target_instances USING btree (experience_id);


--
-- Name: idx_target_instances_participant; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_instances_participant ON forgerange.target_instances USING btree (participant_id);


--
-- Name: idx_target_instances_state; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_instances_state ON forgerange.target_instances USING btree (state);


--
-- Name: idx_target_mitre_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_mitre_target ON forgerange.target_mitre USING btree (target_id);


--
-- Name: idx_target_mitre_technique; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_mitre_technique ON forgerange.target_mitre USING btree (technique_id);


--
-- Name: idx_target_services_service; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_services_service ON forgerange.target_services USING btree (service_id);


--
-- Name: idx_target_services_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_target_services_target ON forgerange.target_services USING btree (target_id);


--
-- Name: idx_targets_active; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_targets_active ON forgerange.targets USING btree (is_active);


--
-- Name: idx_targets_type; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_targets_type ON forgerange.targets USING btree (target_type);


--
-- Name: idx_team_members_role_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_team_members_role_id ON forgerange.team_members USING btree (team_role_id);


--
-- Name: idx_team_members_team_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_team_members_team_id ON forgerange.team_members USING btree (team_id);


--
-- Name: idx_team_members_user_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX idx_team_members_user_id ON forgerange.team_members USING btree (user_id);


--
-- Name: ix_anchor_awards_anchor; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchor_awards_anchor ON forgerange.anchor_awards USING btree (anchor_id);


--
-- Name: ix_anchor_awards_awarded_at; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchor_awards_awarded_at ON forgerange.anchor_awards USING btree (awarded_at DESC);


--
-- Name: ix_anchor_awards_participant; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchor_awards_participant ON forgerange.anchor_awards USING btree (participant_id);


--
-- Name: ix_anchor_rules_anchor; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchor_rules_anchor ON forgerange.anchor_rules USING btree (anchor_id);


--
-- Name: ix_anchor_rules_target; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchor_rules_target ON forgerange.anchor_rules USING btree (target_instance_id);


--
-- Name: ix_anchors_root_anchor; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchors_root_anchor ON forgerange.anchors USING btree (root_anchor_id);


--
-- Name: ix_anchors_source_anchor; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_anchors_source_anchor ON forgerange.anchors USING btree (source_anchor_id);


--
-- Name: ix_evidence_events_actor; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_actor ON forgerange.evidence_events USING btree (actor_type, actor_id);


--
-- Name: ix_evidence_events_object; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_object ON forgerange.evidence_events USING btree (object_type, object_id);


--
-- Name: ix_evidence_events_objective; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_objective ON forgerange.evidence_events USING btree (objective_id);


--
-- Name: ix_evidence_events_skill; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_skill ON forgerange.evidence_events USING btree (skill_id);


--
-- Name: ix_evidence_events_target_instance; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_target_instance ON forgerange.evidence_events USING btree (target_instance_id);


--
-- Name: ix_evidence_events_time; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_events_time ON forgerange.evidence_events USING btree (occurred_at DESC);


--
-- Name: ix_evidence_records_experience; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_records_experience ON forgerange.evidence_records USING btree (experience_id);


--
-- Name: ix_evidence_records_participant; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_records_participant ON forgerange.evidence_records USING btree (participant_id);


--
-- Name: ix_evidence_records_target_instance; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_records_target_instance ON forgerange.evidence_records USING btree (target_instance_id);


--
-- Name: ix_evidence_records_time; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_evidence_records_time ON forgerange.evidence_records USING btree (statement_timestamp DESC);


--
-- Name: ix_experience_transitions_experience_time; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_experience_transitions_experience_time ON forgerange.experience_lifecycle_transitions USING btree (experience_id, occurred_at DESC);


--
-- Name: ix_objective_skill_map_skill; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_objective_skill_map_skill ON forgerange.objective_skill_map USING btree (skill_id);


--
-- Name: ix_objectives_default_dreyfus; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_objectives_default_dreyfus ON forgerange.objectives USING btree (default_dreyfus_level);


--
-- Name: ix_skill_edges_from; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_skill_edges_from ON forgerange.skill_edges USING btree (from_skill_id);


--
-- Name: ix_skill_edges_to; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_skill_edges_to ON forgerange.skill_edges USING btree (to_skill_id);


--
-- Name: ix_skill_nodes_kind; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_skill_nodes_kind ON forgerange.skill_nodes USING btree (kind);


--
-- Name: ix_skill_nodes_parent_id; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX ix_skill_nodes_parent_id ON forgerange.skill_nodes USING btree (parent_id);


--
-- Name: session_anchor_flags_anchor_idx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX session_anchor_flags_anchor_idx ON forgerange.session_anchor_flags USING btree (anchor_id);


--
-- Name: session_events_session_id_idx; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE INDEX session_events_session_id_idx ON forgerange.session_events USING btree (session_id, occurred_at);


--
-- Name: uq_session_vm_allocations_session_role_ip; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX uq_session_vm_allocations_session_role_ip ON forgerange.session_vm_allocations USING btree (session_id, role, assigned_ip);


--
-- Name: ux_evidence_records_lrs_statement; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX ux_evidence_records_lrs_statement ON forgerange.evidence_records USING btree (lrs_statement_id);


--
-- Name: ux_experience_transition_request; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX ux_experience_transition_request ON forgerange.experience_lifecycle_transitions USING btree (experience_id, request_id) WHERE (request_id IS NOT NULL);


--
-- Name: ux_skill_nodes_code; Type: INDEX; Schema: forgerange; Owner: -
--

CREATE UNIQUE INDEX ux_skill_nodes_code ON forgerange.skill_nodes USING btree (code) WHERE (code IS NOT NULL);


--
-- Name: anchor_claims anchor_claims_append_only; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER anchor_claims_append_only BEFORE UPDATE ON forgerange.anchor_claims FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_claims_append_only();


--
-- Name: anchor_context_requirements anchor_context_requirements_guard_awarded; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER anchor_context_requirements_guard_awarded BEFORE INSERT OR DELETE OR UPDATE ON forgerange.anchor_context_requirements FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_children_guard_awarded();


--
-- Name: anchor_rules anchor_rules_guard_awarded; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER anchor_rules_guard_awarded BEFORE INSERT OR DELETE OR UPDATE ON forgerange.anchor_rules FOR EACH ROW EXECUTE FUNCTION forgerange.anchor_children_guard_awarded();


--
-- Name: anchors anchors_guard_awarded; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER anchors_guard_awarded BEFORE DELETE OR UPDATE ON forgerange.anchors FOR EACH ROW EXECUTE FUNCTION forgerange.anchors_guard_awarded();


--
-- Name: anchors anchors_set_lineage; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER anchors_set_lineage BEFORE INSERT OR UPDATE ON forgerange.anchors FOR EACH ROW EXECUTE FUNCTION forgerange.anchors_set_lineage();


--
-- Name: experience_sessions experience_sessions_framing_immutable; Type: TRIGGER; Schema: forgerange; Owner: -
--

CREATE TRIGGER experience_sessions_framing_immutable BEFORE UPDATE ON forgerange.experience_sessions FOR EACH ROW EXECUTE FUNCTION forgerange.experience_sessions_framing_immutable();


--
-- Name: anchor_award_proposals anchor_award_proposals_evidence_record_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_award_proposals
    ADD CONSTRAINT anchor_award_proposals_evidence_record_id_fkey FOREIGN KEY (evidence_record_id) REFERENCES forgerange.evidence_records(id) ON DELETE CASCADE;


--
-- Name: anchor_award_proposals anchor_award_proposals_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_award_proposals
    ADD CONSTRAINT anchor_award_proposals_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: anchor_awards anchor_awards_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_awards
    ADD CONSTRAINT anchor_awards_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE RESTRICT;


--
-- Name: anchor_awards anchor_awards_evidence_record_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_awards
    ADD CONSTRAINT anchor_awards_evidence_record_id_fkey FOREIGN KEY (evidence_record_id) REFERENCES forgerange.evidence_records(id) ON DELETE SET NULL;


--
-- Name: anchor_awards anchor_awards_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_awards
    ADD CONSTRAINT anchor_awards_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: anchor_claims anchor_claims_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE RESTRICT;


--
-- Name: anchor_claims anchor_claims_contradiction_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_contradiction_session_id_fkey FOREIGN KEY (contradiction_session_id) REFERENCES forgerange.experience_sessions(id) ON DELETE SET NULL;


--
-- Name: anchor_claims anchor_claims_evidence_record_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_evidence_record_id_fkey FOREIGN KEY (evidence_record_id) REFERENCES forgerange.evidence_records(id) ON DELETE SET NULL;


--
-- Name: anchor_claims anchor_claims_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: anchor_claims anchor_claims_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_claims
    ADD CONSTRAINT anchor_claims_session_id_fkey FOREIGN KEY (session_id) REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE;


--
-- Name: anchor_context_requirements anchor_context_requirements_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_context_requirements
    ADD CONSTRAINT anchor_context_requirements_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE CASCADE;


--
-- Name: anchor_context_requirements anchor_context_requirements_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_context_requirements
    ADD CONSTRAINT anchor_context_requirements_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skills(id) ON DELETE CASCADE;


--
-- Name: anchor_rules anchor_rules_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_rules
    ADD CONSTRAINT anchor_rules_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE CASCADE;


--
-- Name: anchor_rules anchor_rules_target_instance_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchor_rules
    ADD CONSTRAINT anchor_rules_target_instance_id_fkey FOREIGN KEY (target_instance_id) REFERENCES forgerange.target_instances(id) ON DELETE SET NULL;


--
-- Name: anchors anchors_dimension_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_dimension_fk FOREIGN KEY (dimension_key) REFERENCES forgerange.dimensions(key) ON DELETE SET NULL;


--
-- Name: anchors anchors_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: anchors anchors_framework_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_framework_fk FOREIGN KEY (framework_id) REFERENCES forgerange.frameworks(id) ON DELETE SET NULL;


--
-- Name: anchors anchors_root_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_root_anchor_id_fkey FOREIGN KEY (root_anchor_id) REFERENCES forgerange.anchors(id);


--
-- Name: anchors anchors_source_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.anchors
    ADD CONSTRAINT anchors_source_anchor_id_fkey FOREIGN KEY (source_anchor_id) REFERENCES forgerange.anchors(id) ON DELETE RESTRICT;


--
-- Name: event_teams event_teams_event_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.event_teams
    ADD CONSTRAINT event_teams_event_id_fkey FOREIGN KEY (event_id) REFERENCES forgerange.events(id) ON DELETE CASCADE;


--
-- Name: event_teams event_teams_team_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.event_teams
    ADD CONSTRAINT event_teams_team_id_fkey FOREIGN KEY (team_id) REFERENCES forgerange.teams(id) ON DELETE CASCADE;


--
-- Name: events_log events_log_event_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events_log
    ADD CONSTRAINT events_log_event_id_fkey FOREIGN KEY (event_id) REFERENCES forgerange.events(id) ON DELETE CASCADE;


--
-- Name: events_log events_log_team_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events_log
    ADD CONSTRAINT events_log_team_id_fkey FOREIGN KEY (team_id) REFERENCES forgerange.teams(id) ON DELETE SET NULL;


--
-- Name: events_log events_log_user_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events_log
    ADD CONSTRAINT events_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES forgerange.users(id) ON DELETE SET NULL;


--
-- Name: events events_mitre_tactic_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events
    ADD CONSTRAINT events_mitre_tactic_id_fkey FOREIGN KEY (mitre_tactic_id) REFERENCES mitre.attack_tactics(id);


--
-- Name: events events_mitre_technique_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events
    ADD CONSTRAINT events_mitre_technique_id_fkey FOREIGN KEY (mitre_technique_id) REFERENCES mitre.attack_techniques(id);


--
-- Name: events events_org_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.events
    ADD CONSTRAINT events_org_fk FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;


--
-- Name: evidence_events evidence_events_objective_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_events
    ADD CONSTRAINT evidence_events_objective_id_fkey FOREIGN KEY (objective_id) REFERENCES forgerange.objectives(id) ON DELETE SET NULL;


--
-- Name: evidence_events evidence_events_sensor_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_events
    ADD CONSTRAINT evidence_events_sensor_fk FOREIGN KEY (sensor_id) REFERENCES forgerange.sensors(id) ON DELETE SET NULL;


--
-- Name: evidence_events evidence_events_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_events
    ADD CONSTRAINT evidence_events_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skill_nodes(id) ON DELETE SET NULL;


--
-- Name: evidence_events evidence_events_target_instance_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_events
    ADD CONSTRAINT evidence_events_target_instance_id_fkey FOREIGN KEY (target_instance_id) REFERENCES forgerange.target_instances(id) ON DELETE SET NULL;


--
-- Name: evidence_records evidence_records_experience_assignment_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_experience_assignment_id_fkey FOREIGN KEY (experience_assignment_id) REFERENCES forgerange.experience_assignments(id) ON DELETE SET NULL;


--
-- Name: evidence_records evidence_records_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: evidence_records evidence_records_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: evidence_records evidence_records_sensor_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_sensor_fk FOREIGN KEY (sensor_id) REFERENCES forgerange.sensors(id) ON DELETE SET NULL;


--
-- Name: evidence_records evidence_records_target_instance_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.evidence_records
    ADD CONSTRAINT evidence_records_target_instance_id_fkey FOREIGN KEY (target_instance_id) REFERENCES forgerange.target_instances(id) ON DELETE SET NULL;


--
-- Name: experience_dimensions experience_dimensions_dimension_key_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_dimensions
    ADD CONSTRAINT experience_dimensions_dimension_key_fkey FOREIGN KEY (dimension_key) REFERENCES forgerange.dimensions(key) ON DELETE CASCADE;


--
-- Name: experience_dimensions experience_dimensions_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_dimensions
    ADD CONSTRAINT experience_dimensions_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_frameworks experience_frameworks_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_frameworks
    ADD CONSTRAINT experience_frameworks_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_frameworks experience_frameworks_framework_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_frameworks
    ADD CONSTRAINT experience_frameworks_framework_id_fkey FOREIGN KEY (framework_id) REFERENCES forgerange.frameworks(id) ON DELETE CASCADE;


--
-- Name: experience_lifecycle_transitions experience_lifecycle_transitions_actor_org_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_lifecycle_transitions
    ADD CONSTRAINT experience_lifecycle_transitions_actor_org_id_fkey FOREIGN KEY (actor_org_id) REFERENCES forgerange.organizations(id);


--
-- Name: experience_lifecycle_transitions experience_lifecycle_transitions_actor_user_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_lifecycle_transitions
    ADD CONSTRAINT experience_lifecycle_transitions_actor_user_id_fkey FOREIGN KEY (actor_user_id) REFERENCES forgerange.users(id);


--
-- Name: experience_lifecycle_transitions experience_lifecycle_transitions_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_lifecycle_transitions
    ADD CONSTRAINT experience_lifecycle_transitions_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_mode_overlays experience_mode_overlays_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_mode_overlays
    ADD CONSTRAINT experience_mode_overlays_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_mode_overlays experience_mode_overlays_mode_overlay_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_mode_overlays
    ADD CONSTRAINT experience_mode_overlays_mode_overlay_id_fkey FOREIGN KEY (mode_overlay_id) REFERENCES forgerange.mode_overlays(id) ON DELETE CASCADE;


--
-- Name: experience_objectives experience_objectives_experience_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_objectives
    ADD CONSTRAINT experience_objectives_experience_fk FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_objectives experience_objectives_objective_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_objectives
    ADD CONSTRAINT experience_objectives_objective_fk FOREIGN KEY (objective_id) REFERENCES forgerange.objectives(id) ON DELETE CASCADE;


--
-- Name: experience_participants experience_participants_assigned_by_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_participants
    ADD CONSTRAINT experience_participants_assigned_by_fkey FOREIGN KEY (assigned_by) REFERENCES forgerange.users(id) ON DELETE SET NULL;


--
-- Name: experience_required_sensors experience_required_sensors_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_required_sensors
    ADD CONSTRAINT experience_required_sensors_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE SET NULL;


--
-- Name: experience_required_sensors experience_required_sensors_dimension_key_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_required_sensors
    ADD CONSTRAINT experience_required_sensors_dimension_key_fkey FOREIGN KEY (dimension_key) REFERENCES forgerange.dimensions(key) ON DELETE SET NULL;


--
-- Name: experience_required_sensors experience_required_sensors_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_required_sensors
    ADD CONSTRAINT experience_required_sensors_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_required_sensors experience_required_sensors_sensor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_required_sensors
    ADD CONSTRAINT experience_required_sensors_sensor_id_fkey FOREIGN KEY (sensor_id) REFERENCES forgerange.sensors(id) ON DELETE CASCADE;


--
-- Name: experience_sessions experience_sessions_experience_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_experience_id_fkey FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_sessions experience_sessions_framing_assigned_by_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_framing_assigned_by_fkey FOREIGN KEY (framing_assigned_by) REFERENCES forgerange.users(id) ON DELETE SET NULL;


--
-- Name: experience_sessions experience_sessions_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: experience_sessions experience_sessions_proxmox_node_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_sessions
    ADD CONSTRAINT experience_sessions_proxmox_node_id_fkey FOREIGN KEY (proxmox_node_id) REFERENCES forgerange.proxmox_nodes(id);


--
-- Name: experiences experiences_event_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experiences
    ADD CONSTRAINT experiences_event_fk FOREIGN KEY (event_id) REFERENCES forgerange.events(id) ON DELETE SET NULL;


--
-- Name: experiences experiences_supersedes_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experiences
    ADD CONSTRAINT experiences_supersedes_fk FOREIGN KEY (supersedes_experience_id) REFERENCES forgerange.experiences(id) ON DELETE SET NULL;


--
-- Name: experience_assignments fk_exp_assign_experience; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_assignments
    ADD CONSTRAINT fk_exp_assign_experience FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_assignments fk_exp_assign_participant; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_assignments
    ADD CONSTRAINT fk_exp_assign_participant FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: experience_assignments fk_exp_assign_target_instance; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_assignments
    ADD CONSTRAINT fk_exp_assign_target_instance FOREIGN KEY (target_instance_id) REFERENCES forgerange.target_instances(id) ON DELETE CASCADE;


--
-- Name: experience_participants fk_exp_part_experience; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_participants
    ADD CONSTRAINT fk_exp_part_experience FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE CASCADE;


--
-- Name: experience_participants fk_exp_part_participant; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experience_participants
    ADD CONSTRAINT fk_exp_part_participant FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: experiences fk_experiences_org; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.experiences
    ADD CONSTRAINT fk_experiences_org FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;


--
-- Name: participants fk_participant_org; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.participants
    ADD CONSTRAINT fk_participant_org FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;


--
-- Name: participants fk_participant_team; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.participants
    ADD CONSTRAINT fk_participant_team FOREIGN KEY (team_id) REFERENCES forgerange.teams(id) ON DELETE SET NULL;


--
-- Name: participants fk_participant_user; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.participants
    ADD CONSTRAINT fk_participant_user FOREIGN KEY (user_id) REFERENCES forgerange.users(id) ON DELETE SET NULL;


--
-- Name: target_instances fk_target_instances_experience; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_instances
    ADD CONSTRAINT fk_target_instances_experience FOREIGN KEY (experience_id) REFERENCES forgerange.experiences(id) ON DELETE SET NULL;


--
-- Name: target_instances fk_target_instances_participant; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_instances
    ADD CONSTRAINT fk_target_instances_participant FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE SET NULL;


--
-- Name: target_instances fk_target_instances_target; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_instances
    ADD CONSTRAINT fk_target_instances_target FOREIGN KEY (target_id) REFERENCES forgerange.targets(id) ON DELETE CASCADE;


--
-- Name: network_bridges network_bridges_allocated_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.network_bridges
    ADD CONSTRAINT network_bridges_allocated_session_id_fkey FOREIGN KEY (allocated_session_id) REFERENCES forgerange.experience_sessions(id);


--
-- Name: network_bridges network_bridges_proxmox_node_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.network_bridges
    ADD CONSTRAINT network_bridges_proxmox_node_id_fkey FOREIGN KEY (proxmox_node_id) REFERENCES forgerange.proxmox_nodes(id);


--
-- Name: objective_edges objective_edge_from_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_edges
    ADD CONSTRAINT objective_edge_from_fk FOREIGN KEY (from_objective_id) REFERENCES forgerange.objectives(id) ON DELETE CASCADE;


--
-- Name: objective_edges objective_edge_to_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_edges
    ADD CONSTRAINT objective_edge_to_fk FOREIGN KEY (to_objective_id) REFERENCES forgerange.objectives(id) ON DELETE CASCADE;


--
-- Name: objective_skill_map objective_skill_map_objective_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_skill_map
    ADD CONSTRAINT objective_skill_map_objective_id_fkey FOREIGN KEY (objective_id) REFERENCES forgerange.objectives(id) ON DELETE CASCADE;


--
-- Name: objective_skill_map objective_skill_map_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.objective_skill_map
    ADD CONSTRAINT objective_skill_map_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skill_nodes(id) ON DELETE CASCADE;


--
-- Name: proxmox_guest_marks proxmox_guest_marks_node_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_guest_marks
    ADD CONSTRAINT proxmox_guest_marks_node_fkey FOREIGN KEY (node_id) REFERENCES forgerange.proxmox_nodes(id) ON DELETE CASCADE;


--
-- Name: proxmox_target_metadata proxmox_target_metadata_vm_fk; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_target_metadata
    ADD CONSTRAINT proxmox_target_metadata_vm_fk FOREIGN KEY (proxmox_vm_id) REFERENCES forgerange.proxmox_vms(id) ON DELETE RESTRICT;


--
-- Name: proxmox_vms proxmox_vms_node_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.proxmox_vms
    ADD CONSTRAINT proxmox_vms_node_id_fkey FOREIGN KEY (node_id) REFERENCES forgerange.proxmox_nodes(id) ON DELETE RESTRICT;


--
-- Name: remediation_rules remediation_rules_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.remediation_rules
    ADD CONSTRAINT remediation_rules_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skill_nodes(id) ON DELETE CASCADE;


--
-- Name: remediation_rules remediation_rules_target_objective_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.remediation_rules
    ADD CONSTRAINT remediation_rules_target_objective_id_fkey FOREIGN KEY (target_objective_id) REFERENCES forgerange.objectives(id) ON DELETE SET NULL;


--
-- Name: sensor_dimension_support sensor_dimension_support_dimension_key_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.sensor_dimension_support
    ADD CONSTRAINT sensor_dimension_support_dimension_key_fkey FOREIGN KEY (dimension_key) REFERENCES forgerange.dimensions(key) ON DELETE CASCADE;


--
-- Name: sensor_dimension_support sensor_dimension_support_sensor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.sensor_dimension_support
    ADD CONSTRAINT sensor_dimension_support_sensor_id_fkey FOREIGN KEY (sensor_id) REFERENCES forgerange.sensors(id) ON DELETE CASCADE;


--
-- Name: session_anchor_flags session_anchor_flags_anchor_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_anchor_flags
    ADD CONSTRAINT session_anchor_flags_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES forgerange.anchors(id) ON DELETE RESTRICT;


--
-- Name: session_anchor_flags session_anchor_flags_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_anchor_flags
    ADD CONSTRAINT session_anchor_flags_session_id_fkey FOREIGN KEY (session_id) REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE;


--
-- Name: session_events session_events_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_events
    ADD CONSTRAINT session_events_session_id_fkey FOREIGN KEY (session_id) REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE;


--
-- Name: session_vm_allocations session_vm_allocations_proxmox_vm_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_vm_allocations
    ADD CONSTRAINT session_vm_allocations_proxmox_vm_id_fkey FOREIGN KEY (proxmox_vm_id) REFERENCES forgerange.proxmox_vms(id) ON DELETE RESTRICT;


--
-- Name: session_vm_allocations session_vm_allocations_session_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.session_vm_allocations
    ADD CONSTRAINT session_vm_allocations_session_id_fkey FOREIGN KEY (session_id) REFERENCES forgerange.experience_sessions(id) ON DELETE CASCADE;


--
-- Name: skill_assertions skill_assertions_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_assertions
    ADD CONSTRAINT skill_assertions_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: skill_assertions skill_assertions_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_assertions
    ADD CONSTRAINT skill_assertions_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skills(id) ON DELETE CASCADE;


--
-- Name: skill_edges skill_edges_from_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_edges
    ADD CONSTRAINT skill_edges_from_skill_id_fkey FOREIGN KEY (from_skill_id) REFERENCES forgerange.skill_nodes(id) ON DELETE CASCADE;


--
-- Name: skill_edges skill_edges_to_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_edges
    ADD CONSTRAINT skill_edges_to_skill_id_fkey FOREIGN KEY (to_skill_id) REFERENCES forgerange.skill_nodes(id) ON DELETE CASCADE;


--
-- Name: skill_nodes skill_nodes_parent_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_nodes
    ADD CONSTRAINT skill_nodes_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES forgerange.skill_nodes(id) ON DELETE SET NULL;


--
-- Name: skill_progress_state skill_progress_state_participant_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_progress_state
    ADD CONSTRAINT skill_progress_state_participant_id_fkey FOREIGN KEY (participant_id) REFERENCES forgerange.participants(id) ON DELETE CASCADE;


--
-- Name: skill_progress_state skill_progress_state_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_progress_state
    ADD CONSTRAINT skill_progress_state_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skills(id) ON DELETE CASCADE;


--
-- Name: skill_rules skill_rules_skill_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.skill_rules
    ADD CONSTRAINT skill_rules_skill_id_fkey FOREIGN KEY (skill_id) REFERENCES forgerange.skills(id) ON DELETE CASCADE;


--
-- Name: target_cves target_cves_cve_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_cves
    ADD CONSTRAINT target_cves_cve_id_fkey FOREIGN KEY (cve_id) REFERENCES forgerange.cves(id) ON DELETE CASCADE;


--
-- Name: target_industries target_industries_industry_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_industries
    ADD CONSTRAINT target_industries_industry_id_fkey FOREIGN KEY (industry_id) REFERENCES forgerange.industries(id) ON DELETE CASCADE;


--
-- Name: target_services target_services_service_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.target_services
    ADD CONSTRAINT target_services_service_id_fkey FOREIGN KEY (service_id) REFERENCES forgerange.services(id) ON DELETE RESTRICT;


--
-- Name: team_members team_members_team_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_members
    ADD CONSTRAINT team_members_team_id_fkey FOREIGN KEY (team_id) REFERENCES forgerange.teams(id) ON DELETE CASCADE;


--
-- Name: team_members team_members_team_role_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_members
    ADD CONSTRAINT team_members_team_role_id_fkey FOREIGN KEY (team_role_id) REFERENCES forgerange.team_roles(id) ON DELETE SET NULL;


--
-- Name: team_members team_members_user_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.team_members
    ADD CONSTRAINT team_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES forgerange.users(id) ON DELETE CASCADE;


--
-- Name: teams teams_org_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.teams
    ADD CONSTRAINT teams_org_id_fkey FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;


--
-- Name: users users_org_id_fkey; Type: FK CONSTRAINT; Schema: forgerange; Owner: -
--

ALTER TABLE ONLY forgerange.users
    ADD CONSTRAINT users_org_id_fkey FOREIGN KEY (org_id) REFERENCES forgerange.organizations(id) ON DELETE SET NULL;


--
-- Name: anchors anchors_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anchors
    ADD CONSTRAINT anchors_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: anchors anchors_mitre_tactic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anchors
    ADD CONSTRAINT anchors_mitre_tactic_id_fkey FOREIGN KEY (mitre_tactic_id) REFERENCES mitre.attack_tactics(id);


--
-- Name: anchors anchors_mitre_technique_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anchors
    ADD CONSTRAINT anchors_mitre_technique_id_fkey FOREIGN KEY (mitre_technique_id) REFERENCES mitre.attack_techniques(id);


--
-- Name: anchors anchors_target_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.anchors
    ADD CONSTRAINT anchors_target_id_fkey FOREIGN KEY (target_id) REFERENCES public.targets(id) ON DELETE CASCADE;


--
-- Name: captures captures_anchor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.captures
    ADD CONSTRAINT captures_anchor_id_fkey FOREIGN KEY (anchor_id) REFERENCES public.anchors(id) ON DELETE CASCADE;


--
-- Name: captures captures_team_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.captures
    ADD CONSTRAINT captures_team_id_fkey FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;


--
-- Name: captures captures_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.captures
    ADD CONSTRAINT captures_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: targets targets_cve_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.targets
    ADD CONSTRAINT targets_cve_id_fkey FOREIGN KEY (cve_id) REFERENCES vuln.cve(cve_id) ON DELETE SET NULL;


--
-- Name: targets targets_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.targets
    ADD CONSTRAINT targets_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: targets targets_mitre_tactic_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.targets
    ADD CONSTRAINT targets_mitre_tactic_id_fkey FOREIGN KEY (mitre_tactic_id) REFERENCES mitre.attack_tactics(id);


--
-- Name: targets targets_mitre_technique_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.targets
    ADD CONSTRAINT targets_mitre_technique_id_fkey FOREIGN KEY (mitre_technique_id) REFERENCES mitre.attack_techniques(id);


--
-- Name: team_members team_members_team_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT team_members_team_id_fkey FOREIGN KEY (team_id) REFERENCES public.teams(id) ON DELETE CASCADE;


--
-- Name: team_members team_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.team_members
    ADD CONSTRAINT team_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: xapi_activities xapi_activities_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_activities
    ADD CONSTRAINT xapi_activities_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.xapi_profile(id) ON DELETE CASCADE;


--
-- Name: xapi_extensions xapi_extensions_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_extensions
    ADD CONSTRAINT xapi_extensions_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.xapi_profile(id) ON DELETE CASCADE;


--
-- Name: xapi_verbs xapi_verbs_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.xapi_verbs
    ADD CONSTRAINT xapi_verbs_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.xapi_profile(id) ON DELETE CASCADE;


--
-- Name: xapi_mapping_anchor xapi_mapping_anchor_activity_id_fkey; Type: FK CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_mapping_anchor
    ADD CONSTRAINT xapi_mapping_anchor_activity_id_fkey FOREIGN KEY (activity_id) REFERENCES public.xapi_activities(id);


--
-- Name: xapi_mapping_event xapi_mapping_event_activity_id_fkey; Type: FK CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_mapping_event
    ADD CONSTRAINT xapi_mapping_event_activity_id_fkey FOREIGN KEY (activity_id) REFERENCES public.xapi_activities(id);


--
-- Name: xapi_mapping_event xapi_mapping_event_verb_id_fkey; Type: FK CONSTRAINT; Schema: purser; Owner: -
--

ALTER TABLE ONLY purser.xapi_mapping_event
    ADD CONSTRAINT xapi_mapping_event_verb_id_fkey FOREIGN KEY (verb_id) REFERENCES public.xapi_verbs(id);


--
-- PostgreSQL database dump complete
--

\unrestrict 6xS8LxT56y0TFsfhrpHmX3QU8zrXnrAhvY165aNqeJeaBeXWbpi6KFGAvi94vCi

