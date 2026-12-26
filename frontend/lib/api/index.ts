// lib/api/index.ts

import { authApi } from "./auth";
import { orgsApi } from "./orgs";
import { teamsApi } from "./teams";
import { usersApi } from "./users";
import { teamRolesApi } from "./team_roles";
import { teamMembersApi } from "./team_members";
import { proxmoxApi } from "./proxmox";
import { infrastructureApi } from "./infrastructure";
import { rangeAssetsApi, rangeMapApi, rangeStatusApi, rangeToolsApi } from "./rangeAssets";
import { teamEquipmentApi } from "./teamEquipment";
import { selfRegisterApi } from "./selfRegister";
import { classesApi } from "./classes";
import { frameworkCatalogsApi } from "./frameworkCatalogs";
import { learnApi } from "./learn";
import { practiceApi } from "./practice";
import { pathsApi } from "./paths";
import { checkerApi } from "./checker";
import { defenseApi } from "./defense";
import { timelineApi } from "./timeline";
import { economyApi } from "./economy";
import { greyctlApi } from "./greyctl";
import { practiceServersApi } from "./practiceServers";
import { teamProxmoxApi } from "./teamProxmox";
import { gettingStartedApi } from "./gettingStarted";
import { coreBuildsApi } from "./coreBuilds";
import { operationsApi } from "./operations";
import { targetInstancesApi } from "./targetInstances";
import { readAnchorsApi } from "./readAnchors";
import { experiencesApi } from "./experiences";
import * as authoringApi from "./authoring";
import { readExperiencesApi } from "./read/experiences";
import { readSessionCompletionApi } from "./read/sessionCompletion";
import { sessionsApi } from "./sessions";
import { playApi } from "./play";
import { sensorsApi } from "./sensors";
import { dimensionsApi } from "./dimensions";
import { eventsApi } from "./events";
import { eventTeamsApi } from "./eventTeams";
import { targetsApi } from "./targets";
import { dictionaries as dictionariesApi } from "./dictionaries";
import { anchorsApi } from "./anchors";
import { skillsApi } from "./skills";
import { versionApi } from "./version";

export const api = {
  ...versionApi,
  ...authApi,
  ...checkerApi,
  ...defenseApi,
  ...timelineApi,
  ...economyApi,
  ...greyctlApi,
  ...orgsApi,
  ...teamsApi,
  ...usersApi,
  ...teamRolesApi,
  ...teamMembersApi,
  ...proxmoxApi,
  ...infrastructureApi,
  ...rangeAssetsApi,
  ...rangeToolsApi,
  ...rangeStatusApi,
  ...rangeMapApi,
  ...teamEquipmentApi,
  ...selfRegisterApi,
  ...classesApi,
  ...frameworkCatalogsApi,
  ...learnApi,
  ...practiceApi,
  ...pathsApi,
  ...practiceServersApi,
  ...teamProxmoxApi,
  ...gettingStartedApi,
  ...coreBuildsApi,
  ...operationsApi,
  ...targetInstancesApi,
  ...readAnchorsApi,
  ...experiencesApi,
  ...authoringApi,
  ...readExperiencesApi,
  ...readSessionCompletionApi,
  ...sessionsApi,
  ...playApi,
  ...sensorsApi,
  ...dimensionsApi,
  ...eventsApi,
  ...eventTeamsApi,
  ...targetsApi,
  ...dictionariesApi,
  ...anchorsApi,
  ...skillsApi,
};

// ⚠️ NO wildcard re-exports
