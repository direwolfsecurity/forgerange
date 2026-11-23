// lib/api/infrastructure.ts
import { get, post, put, del } from "./client";

export interface VmRecord {
  id: string;
  node_id: string;
  node_name: string | null;
  vm_id: number | null;
  ct_id: number | null;
  vm_type: string;
  name: string | null;
  hostname: string | null;
  role: string;
  power_state: string | null;
  is_managed: boolean;
  ip_addresses: string[];
  last_seen: string | null;
  created_at: string;
  allocations: number;
  in_use: boolean;
}

export interface BridgeRecord {
  id: string;
  node_id: string;
  node_name: string | null;
  name: string;
  state: string;
  allocated_session_id: string | null;
  session_state: string | null;
}

export interface Inventory {
  vms: VmRecord[];
  bridges: BridgeRecord[];
}

export type GuestPurpose = "platform" | "development" | "city";

export interface GuestMark {
  purpose: GuestPurpose;
  group_name: string | null;
  note: string | null;
  name_changed: boolean;
}

export interface LiveGuest {
  vmid: number;
  type: "qemu" | "lxc";
  name: string | null;
  pve_node: string | null;
  status: string | null;
  cpus: number | null;
  mem_used: number | null;
  mem_max: number | null;
  uptime_s: number | null;
  tags: string[];
  recorded: boolean;
  mark: GuestMark | null;
  eligible: boolean;
}

export interface LiveInventory {
  guests: LiveGuest[];
  templates: LiveGuest[];
}

export interface HostStorage {
  name: string;
  type: string | null;
  content: string[];
  active: boolean;
  shared: boolean;
  used: number | null;
  total: number | null;
}

export interface Host {
  name: string;
  uptime_s: number | null;
  cpus: number | null;
  cpu_pct: number | null;
  mem_used: number | null;
  mem_available: number | null;
  mem_total: number | null;
  load: number[];
  pve_version: string | null;
  kernel: string | null;
  storage: HostStorage[];
  configured_capacity: number;
}

export interface LiveBridge {
  name: string;
  active: boolean;
  ports: string | null;
  management: boolean;
  attached: {
    vmid: number;
    name: string | null;
    type: string;
    template: boolean;
    purpose: GuestPurpose | null;
  }[];
  in_pool: boolean;
  pool_id: string | null;
  pool_state: "available" | "allocated" | null;
  registrable: boolean;
  reason: string | null;
  warning: string | null;
}

export interface Bridges {
  bridges: LiveBridge[];
  missing_on_server: { id: string; name: string; state: string }[];
  attachments_verified: boolean;
}

export interface ServiceStatus {
  service: string;
  label: string;
  state: "alive" | "stale" | "never";
  last_beat: string | null;
  age_s: number | null;
  started_at: string | null;
  host: string | null;
  pid: number | null;
  detail: { busy?: boolean; last_cycle_at?: string; [k: string]: unknown };
}

export interface ServicesStatus {
  services: ServiceStatus[];
  queue: { queued: number; oldest_queued_age_s: number | null };
}

export interface StaleRecords {
  record_ids: string[];
  guests_checked: number;
}

export const infrastructureApi = {
  getInventory: () => get<Inventory>("/api/infrastructure/inventory"),

  getLiveInventory: (nodeId: string) =>
    get<LiveInventory>(`/api/infrastructure/nodes/${nodeId}/live`),

  getHost: (nodeId: string) => get<Host>(`/api/infrastructure/nodes/${nodeId}/host`),

  getBridges: (nodeId: string) =>
    get<Bridges>(`/api/infrastructure/nodes/${nodeId}/bridges`),

  registerBridge: (nodeId: string, name: string) =>
    post<{ name: string }, { detail: string }>(
      `/api/infrastructure/nodes/${nodeId}/bridges`,
      { name }
    ),

  removeBridge: (id: string) => del<{ detail: string }>(`/api/infrastructure/bridges/${id}`),

  getServicesStatus: () => get<ServicesStatus>("/api/infrastructure/services"),

  getStaleRecords: (nodeId: string) =>
    get<StaleRecords>(`/api/infrastructure/nodes/${nodeId}/stale-records`),

  markGuest: (
    nodeId: string,
    vmid: number,
    body: { purpose: GuestPurpose; group_name?: string | null; note?: string | null }
  ) => put<typeof body, GuestMark>(`/api/infrastructure/nodes/${nodeId}/guests/${vmid}/mark`, body),

  unmarkGuest: (nodeId: string, vmid: number) =>
    del<{ detail: string }>(`/api/infrastructure/nodes/${nodeId}/guests/${vmid}/mark`),

  cullVmRecord: (id: string) =>
    del<{ detail: string }>(`/api/infrastructure/vms/${id}`),

  releaseBridge: (id: string) =>
    post<undefined, { detail: string }>(`/api/infrastructure/bridges/${id}/release`),
};
