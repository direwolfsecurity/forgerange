import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Organization read access
 *
 * Platform admins can always read.
 * Org admins can read their org.
 * Future-safe for org:read capability.
 */
export function canReadOrgs(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("org:read") ||
    capabilities.includes("org:manage")
  );
}

/**
 * Organization management access
 *
 * Required for create/update/delete orgs.
 */
export function canManageOrgs(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("org:manage")
  );
}
