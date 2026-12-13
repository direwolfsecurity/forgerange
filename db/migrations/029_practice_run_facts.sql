-- 029_practice_run_facts.sql
--
-- Practice labs: per-run facts, for randomized labs.
--
-- A fact is a key=value decided when the lab starts (for example a service
-- picked at random and the port it listens on). A run-facts setup step runs a
-- command on the target at build time and captures its key=value output here;
-- a question with "fact": "<name>" is graded against the captured value.
--
-- This mirrors the flags column (practice_runs.flags): per run, server-side,
-- never sent to a browser. Additive. Apply BEFORE restarting a backend that
-- includes it.

ALTER TABLE forgerange.practice_runs
    ADD COLUMN facts jsonb NOT NULL DEFAULT '{}'::jsonb;
