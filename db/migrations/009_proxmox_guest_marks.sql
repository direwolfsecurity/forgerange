-- 009_proxmox_guest_marks.sql
--
-- Mark Proxmox guests that ForgeRange must not treat as session material.
-- One Proxmox server hosts both the platform itself and lab/target
-- development, so a guest needs a stated purpose:
--
--   platform     runs ForgeRange (PostgreSQL, Analytics, the range manager).
--                Never powered off or destroyed by ForgeRange, never offered
--                as a target or experience VM.
--   development  a "purgatory" for building and testing targets and lab
--                content (e.g. the Bloodhound lab). Same protection, same
--                exclusion from pickers, until it is deliberately promoted.
--
-- An unmarked guest is unchanged: nothing here alters existing behaviour.
-- Templates are a Proxmox concept (template=1) and are not marked here.
--
-- Keyed on (node, vmid) and NOT on the name, deliberately: protection must
-- survive a rename. The reverse risk, Proxmox reusing an id for a different
-- VM, is surfaced instead of ignored: name_when_marked records what the guest
-- was called when marked, so the UI can flag an id whose name has changed.
--
-- ProxmoxClient.stop_vm / destroy_vm read this table and refuse marked
-- guests, failing closed if it cannot be read. Apply this BEFORE restarting a
-- backend/worker that includes that guard, or every stop and destroy will be
-- refused.

CREATE TABLE forgerange.proxmox_guest_marks (
    id               uuid        DEFAULT gen_random_uuid() NOT NULL,
    node_id          uuid        NOT NULL,
    vmid             integer     NOT NULL,
    purpose          text        NOT NULL,
    group_name       text,
    note             text,
    name_when_marked text,
    created_at       timestamp with time zone DEFAULT now() NOT NULL,
    updated_at       timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT proxmox_guest_marks_pkey PRIMARY KEY (id),
    CONSTRAINT proxmox_guest_marks_node_vmid_key UNIQUE (node_id, vmid),
    CONSTRAINT proxmox_guest_marks_purpose_check
        CHECK (purpose = ANY (ARRAY['platform'::text, 'development'::text])),
    CONSTRAINT proxmox_guest_marks_node_fkey
        FOREIGN KEY (node_id) REFERENCES forgerange.proxmox_nodes(id) ON DELETE CASCADE
);
