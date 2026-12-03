-- 017_user_avatar_image.sql
--
-- A player's own picture (avatar, logo or any image), set on My account.
-- The backend re-draws every upload as a 256x256 PNG (app/services/avatars.py)
-- and stores it under uploads/avatars/; this column holds only that file's
-- name. NULL = no picture (the page shows initials).

ALTER TABLE forgerange.users ADD COLUMN IF NOT EXISTS avatar_image text;
