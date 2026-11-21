// lib/api/infrastructure.ts
import { get, post, del } from "./client";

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

export const infrastructureApi = {
  getInventory: () => get<Inventory>("/api/infrastructure/inventory"),

  cullVmRecord: (id: string) =>
    del<{ detail: string }>(`/api/infrastructure/vms/${id}`),

  releaseBridge: (id: string) =>
    post<undefined, { detail: string }>(`/api/infrastructure/bridges/${id}/release`),
};
