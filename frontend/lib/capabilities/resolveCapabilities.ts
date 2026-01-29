// frontend/lib/capabilities/resolveCapabilities.ts

import type { Capability, ScopeContext } from "@/lib/nav/navRegistry";

export type UserRole =
  | "observer"
  | "player"
  | "instructor"
  | "admin"
  | "super_admin";

export type ResolveCapabilitiesInput = {
  role: UserRole;
  scope: ScopeContext;
  deploymentMode: "self_hosted" | "saas";
};

const ALL_CAPABILITIES: Capability[] = [
  "platform:admin",

  // Organizations
  "org:read",
  "org:manage",

  // Directory
  "directory:read",
  "directory:write",

  // Teams
  "teams:read",
  "teams:write",

  // Events
  "events:read",
  "events:write",

  // Content
  "content:read",
  "content:assign",
  "content:write",

  // Play
  "play:access",
  "play:submit",

  // Analytics
  "analytics:read",
  "analytics:export",

  // Infrastructure
  "infra:read",
  "infra:write",
];

const ROLE_PRESETS: Record<UserRole, (Capability | "*")[]> = {
  observer: ["events:read", "teams:read", "analytics:read"],

  player: [
    "events:read",
    "teams:read",
    "analytics:read",
    "play:access",
    "play:submit",
  ],

  instructor: [
    "org:read",
    "events:read",
    "events:write",
    "teams:read",
    "teams:write",
    "directory:read",
    "directory:write",
    "content:read",
    "content:assign",
    "content:write",
    "infra:read",
    "infra:write",
    "analytics:read",
  ],

  admin: [
    "org:read",
    "org:manage",
    "events:read",
    "events:write",
    "teams:read",
    "teams:write",
    "directory:read",
    "directory:write",
    "content:read",
    "content:assign",
    "content:write",
    "infra:read",
    "infra:write",
    "analytics:read",
    "analytics:export",
  ],

  super_admin: ["*", "platform:admin"],
};

function uniq<T>(arr: T[]): T[] {
  return Array.from(new Set(arr));
}

function removeCaps(caps: Capability[], toRemove: Capability[]): Capability[] {
  const remove = new Set(toRemove);
  return caps.filter((c) => !remove.has(c));
}

export function resolveCapabilities(
  input: ResolveCapabilitiesInput
): Capability[] {
  const preset = ROLE_PRESETS[input.role] ?? [];
  if (preset.includes("*")) return ALL_CAPABILITIES;

  let caps = preset.slice() as Capability[];

  // Deployment mode trims (optional, conservative)
  if (input.deploymentMode === "saas") {
    caps = removeCaps(caps, ["platform:admin"]);
  }

  // Contextual pruning (prevents dead UI)
  const { orgId, eventId } = input.scope;

  if (!orgId) {
    caps = removeCaps(caps, [
      "org:read",
      "org:manage",
      "teams:read",
      "infra:read",
      "infra:write",
      "directory:write",
      "content:write",
      "analytics:export",
    ]);
  }

  if (!eventId) {
    caps = removeCaps(caps, ["play:access", "play:submit", "content:assign"]);
  }

  return uniq(caps);
}
