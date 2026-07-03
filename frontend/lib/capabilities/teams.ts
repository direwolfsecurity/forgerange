import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Can the user see teams at all?
 */
export function canReadTeams(
  capabilities?: Capability[]
): boolean {
  if (!capabilities || capabilities.length === 0) return false;
  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("teams:read")
  );
}

/**
 * Can the user create/update teams and manage members?
 */
export function canWriteTeams(
  capabilities?: Capability[]
): boolean {
  if (!capabilities || capabilities.length === 0) return false;

  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("teams:write")
  );
}
