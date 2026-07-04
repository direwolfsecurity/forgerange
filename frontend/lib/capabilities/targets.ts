import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Target catalog read access (browse targets, industries, services, CVEs).
 */
export function canReadTargets(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("content:read") ||
    capabilities.includes("content:write")
  );
}

/**
 * Target authoring access (create/update/delete targets and their
 * industries/services/CVEs).
 */
export function canWriteTargets(capabilities: Capability[]): boolean {
  return capabilities.includes("*") || capabilities.includes("content:write");
}
