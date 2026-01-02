// lib/api/index.ts

import { authApi } from "./auth";
import { orgsApi } from "./orgs";
import { teamsApi } from "./teams";
import { usersApi } from "./users";
import { teamRolesApi } from "./team_roles";
import { teamMembersApi } from "./team_members";
import { proxmoxApi } from "./proxmox";
import { targetInstancesApi } from "./targetInstances";
import { readAnchorsApi } from "./readAnchors";
import * as readApi from "./read";


export const api = {
  ...authApi,
  ...orgsApi,
  ...teamsApi,
  ...usersApi,
  ...teamRolesApi,
  ...teamMembersApi,
  ...proxmoxApi,
  ...targetInstancesApi,
  ...readAnchorsApi,
  ...readApi,
};

export * from "./client";
