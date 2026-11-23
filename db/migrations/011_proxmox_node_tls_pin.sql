-- 011_proxmox_node_tls_pin.sql
--
-- Pin a Proxmox node's TLS certificate. Proxmox serves a self-signed or
-- private-CA certificate, so ordinary verification cannot work; until now
-- every connection skipped verification. With a fingerprint stored, every
-- connection to the node (API, login test, console relay) must present
-- exactly that certificate, checked during the TLS handshake.
--
-- tls_fingerprint is the SHA-256 of the DER certificate, 32 uppercase hex
-- bytes joined by colons: the format the Proxmox UI shows under Certificates.
-- NULL means unpinned, which is today's behaviour, so existing nodes keep
-- working untouched; the admin UI flags them and offers to pin.
--
-- Additive and nullable. The runtime reads the row with SELECT * and treats a
-- missing column as unpinned, so deploy order is not critical, but the API
-- models select the column: apply this BEFORE restarting the backend.

ALTER TABLE forgerange.proxmox_nodes
    ADD COLUMN tls_fingerprint text;

ALTER TABLE forgerange.proxmox_nodes
    ADD CONSTRAINT proxmox_nodes_tls_fingerprint_check
    CHECK (tls_fingerprint IS NULL
           OR tls_fingerprint ~ '^([0-9A-F]{2}:){31}[0-9A-F]{2}$');
