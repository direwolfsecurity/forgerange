import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Proxmox nodes (and the VM / bridge inventory) are platform infrastructure
 * with no org. Backend rule: platform admin (super_admin) only.
 */
export function canManageInfrastructure(capabilities: Capability[]): boolean {
  return capabilities.includes("*") || capabilities.includes("platform:admin");
}

/**
 * The range section (health, inventory, map, checker, grey control, Ansible,
 * running labs). Backend rule: super admin, or range:operate (teachers and
 * admins: the teacher usually runs the white cell).
 */
export function canOperateRange(capabilities: Capability[]): boolean {
  return canManageInfrastructure(capabilities) || capabilities.includes("range:operate");
}
