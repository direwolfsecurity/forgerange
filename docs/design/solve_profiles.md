# Solve profiles (Practice labs first)

Decided by Tim, 2026-12-21 (thread "Decide the future of evidence reporting",
plan doc https://claude.ai/artifact/X2ZpPQ7Z3PSH56HJ4JtUnB):

- Keep the evidence idea from `evidence_model.md`: evidence describes HOW a
  solve happened. Descriptors only, never points, never a grade.
- Drop the old machinery: lifecycle gates, facets, anchor rules, one sensor VM
  per session, LRS-first ingest. The old Experience pages are frozen
  ("Authoring (old)") and get deleted once this is in use.
- Practice first, then Events (range sensor on a core SPAN port, later).
- Suricata only for now (no Zeek). Emerging Threats Open rules are brought in by hand.
- Students may download their own run's capture; captures are kept 7 days.

## How it works

| Piece | Where | What |
|---|---|---|
| Lab sensor VM 8999 | each practice Proxmox server | clone of template `practice-sensor` (range `build-templates.sh --only sensor`), one listen-only card per lab bridge; Suricata + tcpdump + `dw-sensor` |
| `direwolf-lab-mirror` | the Proxmox host (range `sensor-host.sh`) | copies each lab VM's traffic to the sensor card on the same bridge (tc mirred) |
| `runtime/practice_sensor.py` | ForgeRange | makes/starts the sensor VM, runs `dw-sensor` through the guest agent, reads its output in parts |
| `runtime/practice_profiles.py` | Practice worker | queues a profile when a played run ends, reads it 90 s later (flow timeouts), keeps captures 7 days, checks sensors once a minute |
| `app/services/practice/solve_profile.py` | ForgeRange | pure: events -> descriptors, top alerts, contradiction; xAPI result extensions |
| `solve_profiles` (migration 038) | Postgres | one row per watched thing (only `practice_run` today) |

Every lab uses 10.13.13.0/24, so the sensor card (= bridge) is what ties traffic
to one run, plus the run's time window (ready -> stopped, in the sensor's clock;
the worker reads the sensor's clock each time and corrects for drift).

The only automatic flag is the **contradiction**: a right answer while the sensor
saw no traffic between the attacker and any target. Teachers see it (Range >
Logs, "Sensor"); students do not. It is a question to ask, not a verdict.

Each done profile also writes an `observed` learning statement
(`https://forgerange.com/xapi/verbs/observed`) with the descriptors as result
extensions, for the research feed.

## Tests

- `app/tests/learn/test_solve_profile.py`: golden cases on REAL dw-sensor output
  (`fixtures/sensor/`, recorded with the range repo's `tests/netns-e2e.sh`).
- `app/tests/learn/test_practice_profiles.py`: the worker end to end with a fake
  sensor (two runs on one box, clock drift, no sensor, retries, 7-day prune,
  student vs teacher views).

## Defense events: the range sensor and the timeline (migration 041)

The range sensor (range repo `assets/white/range-sensor`) watches a SPAN copy of
the core's edge uplinks, so it sees everything between the team seats and the
rest of the range, never inside a team. ForgeRange copies the alerts to or from
each blue team's seat networks into `event_sensor_alerts` (lazily, when the
timeline is opened, at most once a minute; `event_defense.sensor_pulled_until`
remembers how far). A seat network two teams share belongs to neither.

`GET /api/events/{id}/defense/timeline?team_id=` puts on one line: service
changes between rounds (not every round), red hits, red beacons, IDS alerts
(the same rule between the same two addresses within 5 minutes is one line)
and incident reports. The white cell sees any team, live; a team sees its own
after the end. The white cell can match a report to an alert
(`PUT .../incidents/{id}/alert`), its proof. Alerts never give or take points.

Tests: `app/tests/defense/test_timeline.py`.
