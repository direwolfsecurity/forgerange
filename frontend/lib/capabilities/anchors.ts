import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Anchor catalog read access (browse anchors, rules, context requirements).
 */
export function canReadAnchors(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("content:read") ||
    capabilities.includes("content:write")
  );
}

/**
 * Anchor authoring access (create/update/delete anchors and their
 * rules/context requirements).
 */
export function canWriteAnchors(capabilities: Capability[]): boolean {
  return capabilities.includes("*") || capabilities.includes("content:write");
}
