import type { Capability } from "@/lib/nav/navRegistry";

export function canReadUsers(capabilities: Capability[]) {
  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("directory:read")
  );
}

export function canWriteUsers(capabilities: Capability[]) {
  return (
    capabilities.includes("*") ||
    capabilities.includes("platform:admin") ||
    capabilities.includes("directory:write")
  );
}
