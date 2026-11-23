-- 012_service_heartbeats.sql
--
-- Liveness for the background services (node health checker, session worker,
-- reconciler). None of them has an API, and the worker and reconciler had no
-- systemd unit at all, so nothing could say whether queued sessions were being
-- processed. Each service upserts one row here every ~15 seconds from a small
-- thread (process alive) and puts its own progress in `detail` (last cycle,
-- busy). The admin page reads it; a row older than three beats is "stale".
--
-- One row per service name (free text, so a new service needs no migration).
-- Additive. Apply BEFORE restarting a backend that includes the services
-- endpoint (GET /api/infrastructure/services) or starting a service that
-- beats; until then the endpoint 500s and a beating service logs and carries
-- on (a heartbeat failure never stops a service).

CREATE TABLE forgerange.service_heartbeats (
    service    text        NOT NULL,
    started_at timestamp with time zone NOT NULL,
    last_beat  timestamp with time zone NOT NULL,
    interval_s integer     NOT NULL,
    host       text,
    pid        integer,
    detail     jsonb       DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT service_heartbeats_pkey PRIMARY KEY (service)
);
