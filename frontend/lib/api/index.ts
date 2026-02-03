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
import { experiencesApi } from "./experiences";
import * as authoringApi from "./authoring";
import { readExperiencesApi } from "./read/experiences";
import { sensorsApi } from "./sensors";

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
  ...experiencesApi,
  ...authoringApi,
  ...readExperiencesApi,
  ...sensorsApi,
};

// ⚠️ NO wildcard re-exports
