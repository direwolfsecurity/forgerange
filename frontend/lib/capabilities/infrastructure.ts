import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Proxmox nodes (and the VM / bridge inventory) are platform infrastructure
 * with no org. Backend rule: platform admin (super_admin) only.
 */
export function canManageInfrastructure(capabilities: Capability[]): boolean {
  return capabilities.includes("*") || capabilities.includes("platform:admin");
}
