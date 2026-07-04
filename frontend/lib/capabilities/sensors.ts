import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Sensor catalog read access (browse sensors and their dimension support).
 */
export function canReadSensors(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("content:read") ||
    capabilities.includes("content:write")
  );
}

/**
 * Sensor authoring access (create/update/delete sensors and their
 * dimension-support bindings).
 */
export function canWriteSensors(capabilities: Capability[]): boolean {
  return capabilities.includes("*") || capabilities.includes("content:write");
}
