# Fernet key rotation: runbook

Rotates `FORGERANGE_FERNET_KEY`, the key that encrypts the Proxmox password
stored in `proxmox_nodes.password_encrypted`. No downtime and no schema change.
Design and rationale: `docs/cleanup_and_db_adoption_brief.md` ("Fernet key
rotation"). Run by the operator, on the Range Manager host, from `/opt/forgerange`.

## What this does and does not fix

- The current key is in git history (an early `.env`). Anyone with the repo and
  a database dump can recover the stored Proxmox password.
- Rotating makes the stored token readable only with the **new** key. An *old*
  dump still decrypts with the old key, so this does not un-leak a password
  already exposed. **Change the Proxmox password afterwards** (edit the node in
  `/admin/proxmox`; saving re-encrypts it under the new key), or move to an API
  token.
- The script re-encrypts only `proxmox_nodes.password_encrypted`. The one-login
  signing keys (`proxmox_signins.signing_key_encrypted`) use the same key: before
  you drop the old one, turn one login on again for each team server
  (Admin → Proxmox → Team servers), which makes a new signing key. Phone codes
  (`user_phone_codes.secret_encrypted`) too: turn them off and on again. The
  backup server's two secrets (`practice_backup_servers.secret_encrypted`, `teams_secret_encrypted`) too:
  forget it and connect it again. The LRS client
  secret (`public.lrs_connections.client_secret`) is plaintext today; that is a
  separate backlog item.

## Services that must be restarted on every key change

The key is read once at import. Restart every service that imports the app:

```
sudo systemctl restart forgerange forgerange-node-health
# and, if you have enabled them:
sudo systemctl restart forgerange-session-worker forgerange-reconciler
```

## Procedure

1. **Generate the new key**
   ```
   source venv/bin/activate
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. **List both keys, newest first**, in `.env` (untracked; keep it `chmod 600`):
   ```
   FORGERANGE_FERNET_KEY=<NEW>,<OLD>
   ```
   Restart the services above. A malformed or duplicated key stops the app at
   boot with a message naming the key's position (never its value).
3. **Check nothing broke**: `/admin/proxmox`, *Test connection* (the node must
   report online; the node health service reports it too).
4. **Dry run** (read-only):
   ```
   source .env   # or rely on the script loading .env
   python scripts/rotate_fernet.py
   ```
   Expect each node as `#2  rotate` (still on the old key). Any `undecryptable`
   row means the old key is missing from the list: stop and fix that first.
5. **Apply**, with a backup of the old tokens (written before the commit, mode
   600, never overwritten):
   ```
   python scripts/rotate_fernet.py --apply --backup-file ~/fernet-backup-$(date +%Y%m%d).json
   ```
   If any node cannot be decrypted, nothing at all is written. On success it
   re-reads each rotated row from a fresh connection and checks the newest key
   alone decrypts it.
6. **Test connection again** (both keys are still listed, so it works either way).
7. **Drop the old key**: `FORGERANGE_FERNET_KEY=<NEW>`, restart the services,
   *Test connection* once more. From here the old key decrypts nothing live.
8. Change the Proxmox password (see above). Delete the backup file once you are
   satisfied; it holds tokens that the old (compromised) key can read.

## Rollback

- **Before step 7**: restore the previous `.env` value. Both keys were listed,
  so every token (old or new) stays readable. Nothing else to undo.
- **After step 7**, if a token must be reverted: re-list `<NEW>,<OLD>`, then put
  the old token back from the backup file:
  `UPDATE forgerange.proxmox_nodes SET password_encrypted = '<token>' WHERE id = '<id>';`
  (owner role; the file maps node id to old token).

## The economy's tokens

The script re-encrypts Proxmox passwords only. After the old key is dropped, load `forgerange.json` again under
**Range > Economy servers**. Until then that page says a saved token can't be read.

## If something fails

- A node showing `decrypt_failed` means a service is running with a key list that
  cannot read the stored token. Fix `.env`, restart the services, then click
  *Test connection*. The health checker will not retry a `decrypt_failed` node
  for 10 minutes on its own.
- The script exits non-zero and says `ABORTED` rather than writing partial results.
