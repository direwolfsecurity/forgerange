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
  | "infra:write"

  // The range section (teacher + admin: the teacher usually runs the white cell)
  | "range:operate"

  // Reset a player's forgotten password (teacher)
  | "players:reset";

export type NavGroupId =
  | "play"
  | "class"
  | "events"
  | "range"
  | "admin"
  | "account";

export type LiveEventRef = {
  eventId: string;
  teamId: string;
  eventName: string;
};

export type ScopeContext = {
  orgId?: string;
  eventId?: string;
  teamId?: string;
  // Set only for a PLAYER whose team is in a running or paused defense event
  // (GET /api/me/live-events). Competition mode is per player: nobody else's
  // menu changes. Teachers never get it, so they keep the full menu.
  liveEvent?: LiveEventRef;
  // True in a multi-org install (Organizations shows only then).
  multiOrg?: boolean;
  // True when this organization has a ClassCoin economy (Play > Economy).
  hasEconomy?: boolean;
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
  // All of these are needed...
  requiredCapabilities: Capability[];
  // ...and, when given, at least one of these.
  anyCapabilities?: Capability[];

  route: (ctx: ScopeContext) => string;

  disabled?: boolean;
  badge?: string;
  visibleWhen?: (ctx: ScopeContext) => boolean;

  // Competition mode (a player in a live event): "only" items show only then,
  // "also" items show both then and normally. Everything else is hidden then.
  competition?: "only" | "also";

  // Entry is designed but its page does not exist yet. Hidden from every
  // renderer (see NAV_ITEMS). Remove the flag when the page ships.
  planned?: boolean;
};

/* ============================================================
 * Nav Groups (menu plan, Tim 2026-12-18)
 *   Play for everyone, Class + Events + Range for teachers,
 *   Admin for the admin, My account in the top bar.
 * ============================================================ */

export const NAV_GROUPS: NavGroup[] = [
  { id: "play", label: "Play", placement: "sidebar", order: 10 },
  { id: "class", label: "Class", placement: "sidebar", order: 20 },
  { id: "events", label: "Events", placement: "sidebar", order: 30 },
  { id: "range", label: "Range", placement: "sidebar", order: 40 },
  { id: "admin", label: "Admin", placement: "sidebar", order: 50 },

  // Topbar-only
  { id: "account", label: "Account", placement: "topbar", order: 90 },
];

const RANGE: Capability[] = ["platform:admin", "range:operate"];

/* ============================================================
 * Nav Items
 * ============================================================ */

const ALL_NAV_ITEMS: NavItem[] = [
  /* ---------------- PLAY (everyone) ---------------- */
  { id: "play.home", label: "Home", icon: "home", group: "play", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: [], route: () => "/" },
  { id: "play.paths", label: "Paths", icon: "route", group: "play", placement: "sidebar", order: 2,
    scope: "self", requiredCapabilities: [], route: () => "/paths" },
  { id: "play.learn", label: "Learn", icon: "graduation-cap", group: "play", placement: "sidebar", order: 3,
    scope: "self", requiredCapabilities: [], route: () => "/learn" },
  { id: "play.practice", label: "Practice", icon: "flask-conical", group: "play", placement: "sidebar", order: 4,
    scope: "self", requiredCapabilities: [], route: () => "/practice" },
  { id: "play.myTeam", label: "My team", icon: "users", group: "play", placement: "sidebar", order: 5,
    scope: "self", requiredCapabilities: [], route: () => "/team" },
  { id: "play.economy", label: "Economy", icon: "coins", group: "play", placement: "sidebar", order: 6,
    scope: "self", requiredCapabilities: [], visibleWhen: (ctx) => Boolean(ctx.hasEconomy), route: () => "/economy" },

  /* ---------------- COMPETITION MODE (a player in a live event) ---------------- */
  { id: "live.event", label: "Event", icon: "swords", group: "play", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: [], competition: "only",
    route: (ctx) => (ctx.liveEvent ? `/events/${ctx.liveEvent.eventId}/team` : "/events") },
  { id: "live.board", label: "Scoreboard", icon: "trophy", group: "play", placement: "sidebar", order: 2,
    scope: "self", requiredCapabilities: [], competition: "only",
    route: (ctx) => (ctx.liveEvent ? `/events/${ctx.liveEvent.eventId}/board` : "/events") },

  /* ---------------- CLASS (teacher) ---------------- */
  { id: "class.classes", label: "Classes", icon: "school", group: "class", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: ["teams:read"], route: () => "/admin/classes" },
  { id: "class.teams", label: "Teams", icon: "users-round", group: "class", placement: "sidebar", order: 2,
    scope: "self", requiredCapabilities: ["teams:read"], route: () => "/admin/teams" },
  { id: "class.players", label: "Players", icon: "user-round", group: "class", placement: "sidebar", order: 3,
    scope: "self", requiredCapabilities: [], anyCapabilities: ["directory:read", "directory:write", "platform:admin"],
    route: () => "/admin/users" },
  { id: "class.progress", label: "Progress", icon: "chart-no-axes-column", group: "class", placement: "sidebar", order: 4,
    scope: "self", requiredCapabilities: ["teams:read"], route: () => "/admin/learn-progress" },
  { id: "class.library", label: "Content library", icon: "library", group: "class", placement: "sidebar", order: 5,
    scope: "self", requiredCapabilities: ["content:read"], route: () => "/admin/library" },

  /* ---------------- EVENTS (teacher, player) ---------------- */
  { id: "events.list", label: "Events", icon: "flag", group: "events", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: ["event:read"], route: () => "/events" },

  /* ---------------- RANGE (teacher, admin) ---------------- */
  { id: "range.health", label: "Range health", icon: "activity", group: "range", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/health" },
  { id: "range.inventory", label: "Inventory", icon: "server", group: "range", placement: "sidebar", order: 2,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range" },
  { id: "range.map", label: "Network map", icon: "network", group: "range", placement: "sidebar", order: 3,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/map" },
  { id: "range.checker", label: "Service checker", icon: "list-checks", group: "range", placement: "sidebar", order: 4,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/checker" },
  { id: "range.grey", label: "Grey control", icon: "globe", group: "range", placement: "sidebar", order: 5,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/grey" },
  { id: "range.ansible", label: "Ansible", icon: "terminal", group: "range", placement: "sidebar", order: 6,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/ansible" },
  // Proxmox logins and servers stay super-admin only on the backend.
  { id: "range.proxmox", label: "Proxmox", icon: "hard-drive", group: "range", placement: "sidebar", order: 7,
    scope: "self", requiredCapabilities: ["platform:admin"], route: () => "/admin/proxmox" },
  { id: "range.running", label: "Running now", icon: "play", group: "range", placement: "sidebar", order: 8,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/running" },
  { id: "range.economy", label: "Economy servers", icon: "pickaxe", group: "range", placement: "sidebar", order: 9,
    scope: "self", requiredCapabilities: [], anyCapabilities: RANGE, route: () => "/admin/range/economy" },

  /* ---------------- ADMIN (admin) ---------------- */
  { id: "admin.orgs", label: "Organizations", icon: "building", group: "admin", placement: "sidebar", order: 1,
    scope: "self", requiredCapabilities: ["platform:admin"], visibleWhen: (ctx) => Boolean(ctx.multiOrg),
    route: () => "/admin/orgs" },
  { id: "admin.logs", label: "Logs", icon: "scroll-text", group: "admin", placement: "sidebar", order: 2,
    scope: "self", requiredCapabilities: ["platform:admin"], route: () => "/admin/logs" },
  { id: "admin.authoring", label: "Authoring (old)", icon: "pencil-ruler", group: "admin", placement: "sidebar", order: 3,
    scope: "self", requiredCapabilities: ["platform:admin"], route: () => "/admin/authoring" },

  /* ---------------- TOP BAR ---------------- */
  { id: "account.profile", label: "My account", icon: "user-circle", group: "account", placement: "topbar", order: 1,
    scope: "self", requiredCapabilities: [], competition: "also", route: () => "/account/profile" },
];

/** What the renderers see: only entries whose page exists. */
export const NAV_ITEMS: NavItem[] = ALL_NAV_ITEMS.filter((i) => !i.planned);

/* ============================================================
 * Shared visibility rule (sidebar + top bar)
 * ============================================================ */

function scopeSatisfied(scope: Scope, ctx: ScopeContext): boolean {
  switch (scope) {
    case "global":
    case "self":
      return true;
    case "org":
      return Boolean(ctx.orgId);
    case "event":
      return Boolean(ctx.eventId);
    case "team":
      return Boolean(ctx.teamId);
    default:
      return false;
  }
}

export function navItemVisible(item: NavItem, caps: Capability[], ctx: ScopeContext): boolean {
  const set = new Set(caps);
  const all = set.has("*"); // platform-admin wildcard, mirrors backend has_capability
  if (!all && !item.requiredCapabilities.every((c) => set.has(c))) return false;
  if (!all && item.anyCapabilities && !item.anyCapabilities.some((c) => set.has(c))) return false;
  const scopes = Array.isArray(item.scope) ? item.scope : [item.scope];
  if (!scopes.some((s) => scopeSatisfied(s, ctx))) return false;
  if (item.visibleWhen && !item.visibleWhen(ctx)) return false;
  if (ctx.liveEvent) return item.competition === "only" || item.competition === "also";
  return item.competition !== "only";
}

/** Pages a player in a live event is sent away from (to the event page). */
export const COMPETITION_REDIRECTS = ["/learn", "/paths", "/practice"];
