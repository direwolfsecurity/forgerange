-- 016_team_equipment_first_login.sql
--
-- Two small additions for the classroom (teams of players with their own
-- range equipment):
--
-- 1. forgerange.team_assets: which range devices (forgerange.range_assets,
--    migration 015) a team has. A device belongs to at most one team at a
--    time, so asset_id is the key. ForgeRange turns this into the
--    team,seat lines of rangeplay's /etc/direwolf-ansible/teams.csv.
--
-- 2. forgerange.users.must_change_password: set for a new player made from a
--    roster (they log in once with a setup code) and after an instructor
--    resets one. Until the player picks a password, the API answers only
--    the "who am I / set my password / log out" calls.
--
-- Additive. Apply BEFORE restarting a backend that includes it.

CREATE TABLE forgerange.team_assets (
    asset_id    uuid NOT NULL,
    team_id     uuid NOT NULL,
    assigned_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT team_assets_pkey PRIMARY KEY (asset_id),
    CONSTRAINT team_assets_asset_id_fkey FOREIGN KEY (asset_id)
        REFERENCES forgerange.range_assets(id) ON DELETE CASCADE,
    CONSTRAINT team_assets_team_id_fkey FOREIGN KEY (team_id)
        REFERENCES forgerange.teams(id) ON DELETE CASCADE
);

CREATE INDEX team_assets_team_id_idx ON forgerange.team_assets (team_id);

ALTER TABLE forgerange.users
    ADD COLUMN must_change_password boolean DEFAULT false NOT NULL;
