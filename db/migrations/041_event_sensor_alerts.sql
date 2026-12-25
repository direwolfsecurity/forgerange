-- 041_event_sensor_alerts.sql
--
-- The range sensor in defense events (Tim 2026-12-21, "Decide the future of
-- evidence reporting", step 6): the IDS alerts the range sensor (range repo
-- assets/white/range-sensor) raised for each team during an event, kept with
-- the event so the white cell timeline and the teams' after-action view still
-- work when the sensor has thrown its own copy away (30 days).
--
-- event_sensor_alerts: one alert to or from a team's seat network, copied from
--   the sensor's /v1/alerts. key = the alert's own identity (time, rule,
--   addresses, ports), so pulling the same minutes twice keeps one row.
--   Alerts never give or take points.
-- event_defense.sensor_pulled_until: how far the copy has got (the sensor's
--   clock). sensor_pulled_at: when ForgeRange last asked. sensor_error: the
--   last problem, in plain words ('' = none).
-- event_incident_reports.alert_id: the alert the white cell matched a team's
--   report to, its proof (like finding_id for a red hit).
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.event_sensor_alerts (
    id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    event_id uuid NOT NULL REFERENCES forgerange.events(id) ON DELETE CASCADE,
    team_id uuid REFERENCES forgerange.teams(id) ON DELETE SET NULL,
    team_name text DEFAULT ''::text NOT NULL,
    at timestamp with time zone NOT NULL,
    sid bigint DEFAULT 0 NOT NULL,
    signature text DEFAULT ''::text NOT NULL,
    category text DEFAULT ''::text NOT NULL,
    severity integer DEFAULT 3 NOT NULL,
    src text DEFAULT ''::text NOT NULL,
    sport integer,
    dst text DEFAULT ''::text NOT NULL,
    dport integer,
    proto text DEFAULT ''::text NOT NULL,
    key text NOT NULL,
    CONSTRAINT event_sensor_alerts_key UNIQUE (event_id, team_id, key)
);
CREATE INDEX event_sensor_alerts_team ON forgerange.event_sensor_alerts (event_id, team_id, at);

ALTER TABLE forgerange.event_defense
    ADD COLUMN sensor_pulled_until timestamp with time zone,
    ADD COLUMN sensor_pulled_at timestamp with time zone,
    ADD COLUMN sensor_error text DEFAULT ''::text NOT NULL;

ALTER TABLE forgerange.event_incident_reports
    ADD COLUMN alert_id uuid REFERENCES forgerange.event_sensor_alerts(id) ON DELETE SET NULL;
