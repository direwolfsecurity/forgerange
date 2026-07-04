// frontend/lib/nav/navRegistry.ts

/* ============================================================
 * Core Types
 * ============================================================ */

export type Scope = "global" | "org" | "event" | "team" | "self";

export type NavPlacement = "sidebar" | "topbar";

export type Capability =
  | "*" // super_admin wildcard, mirrors backend has_capability
  | "platform:admin"

  // Organizations
  | "org:read"
  | "org:manage"

  // Directory
  | "directory:read"
  | "directory:write"

  // Teams
  | "teams:read"
  | "teams:write"

  // Events (backend vocabulary: event:read / event:manage)
  | "event:read"
  | "event:manage"

  // Experiences (backend-enforced authoring capabilities)
  | "experience:read"
  | "experience:write"

  // Content: content:read/content:write are backend-enforced on
  // /api/targets (instructor+admin, both read AND write). content:assign
  // remains aspirational — no route calls assert_has_capability with it yet.
  | "content:read"
  | "content:assign"
  | "content:write"

  // Play
  | "play:access"
  | "play:submit"

  // Analytics
  | "analytics:read"
  | "analytics:export"

  // Infrastructure
  | "infra:read"
  | "infra:write";

export type NavGroupId =
  | "play"
  | "content"
  | "teams"
  | "events"
  | "analytics"
  | "infrastructure"
  | "organization"
  | "platform"
  | "admin"
  | "context"
  | "account";

export type ScopeContext = {
  orgId?: string;
  eventId?: string;
  teamId?: string;
};

export type NavGroup = {
  id: NavGroupId;
  label: string;
  placement: NavPlacement;
  order: number;
};

export type NavItem = {
  id: string;
  label: string;
  icon?: string;

  group: NavGroupId;
  placement: NavPlacement;
  order: number;

  scope: Scope | Scope[];
  requiredCapabilities: Capability[];

  route: (ctx: ScopeContext) => string;

  disabled?: boolean;
  badge?: string;
  visibleWhen?: (ctx: ScopeContext) => boolean;
};

/* ============================================================
 * Nav Groups
 * ============================================================ */

export const NAV_GROUPS: NavGroup[] = [
  { id: "play", label: "Play", placement: "sidebar", order: 10 },
  { id: "content", label: "Content", placement: "sidebar", order: 20 },
  { id: "teams", label: "Teams", placement: "sidebar", order: 30 },
  { id: "events", label: "Events", placement: "sidebar", order: 40 },
  { id: "analytics", label: "Analytics", placement: "sidebar", order: 50 },
  { id: "infrastructure", label: "Infrastructure", placement: "sidebar", order: 60 },
  { id: "organization", label: "Organization", placement: "sidebar", order: 70 },
  { id: "admin", label: "Administration", placement: "sidebar", order: 75 },
  { id: "platform", label: "Platform", placement: "sidebar", order: 80 },

  // Topbar-only
  { id: "context", label: "Context", placement: "topbar", order: 10 },
  { id: "account", label: "Account", placement: "topbar", order: 90 },
];

/* ============================================================
 * Nav Items
 * ============================================================ */

export const NAV_ITEMS: NavItem[] = [
  /* ---------------- PLAY ---------------- */

  {
    id: "play.assignments",
    label: "My Assignments",
    icon: "play",
    group: "play",
    placement: "sidebar",
    order: 10,
    scope: "self",
    requiredCapabilities: ["play:access"],
    route: () => "/play",
  },

  {
    id: "play.team",
    label: "Team Activity",
    icon: "users",
    group: "play",
    placement: "sidebar",
    order: 20,
    scope: "team",
    requiredCapabilities: ["play:access"],
    route: (ctx) => (ctx.teamId ? `/teams/${ctx.teamId}` : "/teams"),
  },

  {
    id: "play.liveEvent",
    label: "Live Event",
    icon: "calendar",
    group: "play",
    placement: "sidebar",
    order: 30,
    scope: "event",
    requiredCapabilities: ["event:read"],
    route: (ctx) => (ctx.eventId ? `/events/${ctx.eventId}` : "/events"),
  },

  {
    id: "play.submissions",
    label: "Submissions",
    icon: "upload",
    group: "play",
    placement: "sidebar",
    order: 40,
    scope: "self",
    requiredCapabilities: ["play:submit"],
    route: () => "/submissions",
  },

  /* ---------------- CONTENT ---------------- */

  {
    id: "content.browse",
    label: "Browse Content",
    icon: "book",
    group: "content",
    placement: "sidebar",
    order: 10,
    scope: "org",
    requiredCapabilities: ["content:read"],
    route: () => "/content",
  },

  {
    id: "content.experiences.list",
    label: "Experiences",
    icon: "flag",
    group: "content",
    placement: "sidebar",
    order: 15,
    scope: "org",
    // Real, working page — gate on the real backend-enforced capability
    // rather than the aspirational content:read (no backend route yet).
    requiredCapabilities: ["experience:read"],
    route: () => "/admin/experiences",
  },

  {
    id: "content.targets.list",
    label: "Targets",
    icon: "cpu",
    group: "content",
    placement: "sidebar",
    order: 17,
    scope: "org",
    requiredCapabilities: ["content:read"],
    route: () => "/targets",
  },

  {
    id: "content.sensors.list",
    label: "Sensors",
    icon: "radio",
    group: "content",
    placement: "sidebar",
    order: 18,
    scope: "org",
    requiredCapabilities: ["content:read"],
    route: () => "/sensors",
  },

  {
    id: "content.assigned",
    label: "Assigned Content",
    icon: "layers",
    group: "content",
    placement: "sidebar",
    order: 20,
    scope: "event",
    requiredCapabilities: ["content:read"],
    route: (ctx) =>
      ctx.eventId ? `/events/${ctx.eventId}/content` : "/events",
  },

  {
    id: "content.create",
    label: "Create Content",
    icon: "plus",
    group: "content",
    placement: "sidebar",
    order: 30,
    scope: "org",
    requiredCapabilities: ["content:write"],
    route: () => "/content/create",
  },

  {
    id: "content.library",
    label: "Content Library",
    icon: "archive",
    group: "content",
    placement: "sidebar",
    order: 40,
    scope: "org",
    requiredCapabilities: ["content:write"],
    route: () => "/content/library",
  },

  /* ---------------- TEAMS ---------------- */

  {
    id: "teams.list",
    label: "Teams",
    icon: "users",
    group: "teams",
    placement: "sidebar",
    order: 10,
    scope: "org",
    requiredCapabilities: ["teams:read"],
    route: () => "/teams",
  },
  {
    id: "teams.roles",
    label: "Team Roles",
    icon: "shield",
    group: "teams",
    placement: "sidebar",
    order: 20,
    scope: "org",
    requiredCapabilities: ["teams:write"],
    route: () => "/teams/roles",
  },

 


  /* ---------------- EVENTS ---------------- */

  {
    id: "events.list",
    label: "Events",
    icon: "calendar",
    group: "events",
    placement: "sidebar",
    order: 10,
    scope: "org",
    requiredCapabilities: ["event:read"],
    route: () => "/events",
  },
  {
    id: "events.manage",
    label: "Manage Events",
    icon: "settings",
    group: "events",
    placement: "sidebar",
    order: 20,
    scope: "org",
    requiredCapabilities: ["event:manage"],
    route: () => "/events/manage",
  },
  {
    id: "events.assignments",
    label: "Assignments",
    icon: "clipboard",
    group: "events",
    placement: "sidebar",
    order: 30,
    scope: "event",
    requiredCapabilities: ["content:assign"],
    route: (ctx) =>
      ctx.eventId ? `/events/${ctx.eventId}/assignments` : "/events",
  },

  /* ---------------- ANALYTICS ---------------- */

  {
    id: "analytics.event",
    label: "Event Progress",
    icon: "bar-chart",
    group: "analytics",
    placement: "sidebar",
    order: 10,
    scope: "event",
    requiredCapabilities: ["analytics:read"],
    route: (ctx) =>
      ctx.eventId ? `/events/${ctx.eventId}/analytics` : "/analytics",
  },
  {
    id: "analytics.org",
    label: "Org Dashboard",
    icon: "activity",
    group: "analytics",
    placement: "sidebar",
    order: 20,
    scope: "org",
    requiredCapabilities: ["analytics:read"],
    route: () => "/analytics",
  },
  {
    id: "analytics.leaderboards",
    label: "Leaderboards",
    icon: "award",
    group: "analytics",
    placement: "sidebar",
    order: 30,
    scope: ["event", "global"],
    requiredCapabilities: ["analytics:read"],
    route: () => "/leaderboards",
  },

  /* ---------------- INFRASTRUCTURE ---------------- */

  {
    id: "infra.proxmox",
    label: "Proxmox Nodes",
    icon: "server",
    group: "infrastructure",
    placement: "sidebar",
    order: 10,
    scope: "org",
    requiredCapabilities: ["infra:read"],
    route: () => "/infrastructure/proxmox",
  },
  {
    id: "infra.instances",
    label: "Target Instances",
    icon: "cpu",
    group: "infrastructure",
    placement: "sidebar",
    order: 20,
    scope: "event",
    requiredCapabilities: ["infra:read"],
    route: (ctx) =>
      ctx.eventId ? `/events/${ctx.eventId}/instances` : "/events",
  },
  {
    id: "infra.provisioning",
    label: "Provisioning",
    icon: "zap",
    group: "infrastructure",
    placement: "sidebar",
    order: 30,
    scope: "event",
    requiredCapabilities: ["infra:write"],
    route: (ctx) =>
      ctx.eventId ? `/events/${ctx.eventId}/provisioning` : "/events",
  },

  /* ---------------- ORGANIZATION ---------------- */

  {
    id: "org.users",
    label: "Users",
    icon: "user",
    group: "organization",
    placement: "sidebar",
    order: 10,
    scope: "org",
    requiredCapabilities: ["directory:write"],
    route: () => "/organization/users",
  },

  /* ---------------- ADMIN (INTERNAL) ---------------- */

{
  id: "admin.orgs",
  label: "Organizations",
  icon: "building",
  group: "admin",
  placement: "sidebar",
  order: 10,
  scope: "global",
  requiredCapabilities: ["org:manage"],
  route: () => "/admin/orgs",
},
{
  id: "admin.teams",
  label: "Teams",
  icon: "users",
  group: "admin",
  placement: "sidebar",
  order: 20,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/teams",
},
{
  id: "admin.users",
  label: "Users",
  icon: "user-cog",
  group: "admin",
  placement: "sidebar",
  order: 30,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/users",
},
{
  id: "admin.teamRoles",
  label: "Team Roles",
  icon: "shield",
  group: "admin",
  placement: "sidebar",
  order: 40,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/team-roles",
},
{
  id: "admin.proxmox",
  label: "Infrastructure",
  icon: "server",
  group: "admin",
  placement: "sidebar",
  order: 50,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/proxmox",
},
{
  id: "admin.events",
  label: "Events",
  icon: "calendar",
  group: "admin",
  placement: "sidebar",
  order: 60,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/events",
},
{
  id: "admin.targets",
  label: "Targets",
  icon: "cpu",
  group: "admin",
  placement: "sidebar",
  order: 70,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/targets",
},
{
  id: "admin.anchors",
  label: "Anchors",
  icon: "flag",
  group: "admin",
  placement: "sidebar",
  order: 80,
  scope: "global",
  requiredCapabilities: ["platform:admin"],
  route: () => "/admin/anchors",
},

  /* ---------------- PLATFORM (SUPER ADMIN) ---------------- */

  {
    id: "platform.orgs",
    label: "Organizations",
    icon: "building",
    group: "platform",
    placement: "sidebar",
    order: 10,
    scope: "global",
    requiredCapabilities: ["platform:admin"],
    route: () => "/platform/organizations",
  },

  /* ---------------- TOPBAR / ACCOUNT ---------------- */

  {
    id: "account.profile",
    label: "Profile",
    icon: "user",
    group: "account",
    placement: "topbar",
    order: 10,
    scope: "self",
    requiredCapabilities: [],
    route: () => "/account/profile",
  },
];
