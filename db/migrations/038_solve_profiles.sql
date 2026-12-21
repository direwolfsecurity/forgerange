-- 038_solve_profiles.sql
--
-- Solve profiles (Tim 2026-12-21, "Decide the future of evidence reporting"):
-- what a sensor saw while something was played, as measured facts. They
-- describe HOW it was solved; they never give or take points.
--
-- solve_profiles: one row per thing that was watched. Today only Practice
--   runs (subject_kind 'practice_run', subject_id = practice_runs.id); event
--   teams and red players come later with the range sensor. state:
--     waiting    the run is over; the sensor is asked once its flows are written
--     done       descriptors filled in
--     no_sensor  the practice server has no lab sensor (labs work the same)
--     error      the sensor could not be read (error says why)
--   descriptors: the measured facts (bytes, flows, ports, time to first
--   packet, alerts ...; see app/services/practice/solve_profile.py).
--   alerts: the top IDS signatures with counts. contradiction: a right flag
--   with no traffic between the attacker and any target (shared flag or a
--   way around the lab). capture_path: the run's capture on the ForgeRange
--   server (kept 7 days, then removed and set back to null).
--
-- proxmox_nodes.sensor_status / sensor_checked_at: the lab sensor's last
--   status (dw-sensor status), shown on Admin > Proxmox.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.solve_profiles (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    subject_kind text NOT NULL CHECK (subject_kind IN ('practice_run')),
    subject_id uuid NOT NULL,
    user_id uuid REFERENCES forgerange.users(id) ON DELETE CASCADE,
    node_id uuid REFERENCES forgerange.proxmox_nodes(id) ON DELETE SET NULL,
    iface text,
    window_start timestamptz NOT NULL,
    window_end timestamptz NOT NULL,
    state text DEFAULT 'waiting' NOT NULL CHECK (state IN ('waiting', 'done', 'no_sensor', 'error')),
    descriptors jsonb DEFAULT '{}'::jsonb NOT NULL,
    alerts jsonb DEFAULT '[]'::jsonb NOT NULL,
    contradiction boolean DEFAULT false NOT NULL,
    capture_path text,
    capture_bytes bigint,
    capture_truncated boolean DEFAULT false NOT NULL,
    tries integer DEFAULT 0 NOT NULL,
    error text,
    created_at timestamptz DEFAULT now() NOT NULL,
    computed_at timestamptz,
    UNIQUE (subject_kind, subject_id)
);

CREATE INDEX solve_profiles_waiting ON forgerange.solve_profiles (state) WHERE state = 'waiting';

ALTER TABLE forgerange.proxmox_nodes
    ADD COLUMN sensor_status jsonb,
    ADD COLUMN sensor_checked_at timestamptz;
