-- 000_external_schemas.sql — FRESH INSTALLS ONLY (db/fresh_install.sh)
--
-- db/schema.sql dumps only the forgerange, public and purser schemas, but a
-- few legacy objects in public point at two schemas that live in the dev
-- database and are not dumped: mitre (ATT&CK reference tables) and vuln
-- (CVE table). They are part of the legacy public tables that are due to be
-- dropped. Until then, a new database needs these minimal, EMPTY tables so
-- schema.sql loads. Nothing in app/ or runtime/ reads them.
--
-- Never run this against an existing database.

CREATE SCHEMA IF NOT EXISTS mitre;
CREATE SCHEMA IF NOT EXISTS vuln;

CREATE TABLE IF NOT EXISTS mitre.attack_tactics (
    id          uuid PRIMARY KEY,
    external_id text,
    name        text
);

CREATE TABLE IF NOT EXISTS mitre.attack_techniques (
    id          uuid PRIMARY KEY,
    external_id text,
    name        text
);

CREATE TABLE IF NOT EXISTS vuln.cve (
    cve_id text PRIMARY KEY
);
