import type { AssetKind, AssetStatus, AssetZone } from "@/lib/api/rangeAssets";

export const ZONE_LABEL: Record<AssetZone, string> = {
  core: "Core network",
  grey: "Grey (the range's own internet)",
  white: "White cell (control)",
  red: "Red cell",
  seat: "Blue teams (firewalls and servers)",
  targets: "Targets",
  city: "Cyber City",
  infrastructure: "Infrastructure",
};

export const KIND_LABEL: Record<AssetKind, string> = {
  switch: "Switch",
  router: "Router",
  firewall: "Firewall",
  hypervisor: "Hypervisor",
  vm: "VM",
  container: "Container",
  pi: "Raspberry Pi",
  appliance: "Appliance",
  other: "Other",
};

export const STATUS_LABEL: Record<AssetStatus, string> = {
  planned: "Planned",
  building: "Being built",
  built: "Built",
  verified: "Verified",
  not_deployed: "Not deployed",
  retired: "Retired",
};

// No green here: green means territory held, nothing else (design rule).
export const STATUS_CLASS: Record<AssetStatus, string> = {
  planned: "text-comp-text-faint",
  building: "text-comp-signal",
  built: "text-comp-text",
  verified: "text-comp-telemetry",
  not_deployed: "text-comp-text-dim",
  retired: "text-comp-text-faint line-through",
};
