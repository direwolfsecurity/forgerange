// frontend/lib/api/targets.ts

import { apiFetch } from "@/lib/api/client";

export type Target = {
  id: string;
  name: string;
  description?: string | null;
  target_type: string;
  latitude?: number | null;
  longitude?: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
};

export type CreateTargetPayload = {
  name: string;
  description?: string | null;
  target_type: string;
  latitude?: number | null;
  longitude?: number | null;
  is_active?: boolean;
  industry_ids?: string[];
};

export type UpdateTargetPayload = Partial<CreateTargetPayload>;

export type Industry = {
  id: string;
  name: string;
  description?: string | null;
};

export type TargetService = {
  id: string;
  target_id: string;
  service_id: string;
  port?: number | null;
  metadata_json?: Record<string, unknown> | null;
  service?: {
    id?: string | null;
    name?: string | null;
    protocol?: string | null;
    default_port?: number | null;
    description?: string | null;
  } | null;
};

export type TargetCve = {
  id: string;
  target_id: string;
  notes?: string | null;
  cve?: {
    id?: string | null;
    cve_id?: string | null;
    cvss_score?: number | null;
    cvss_vector?: string | null;
    summary?: string | null;
  } | null;
};

export type TargetScoring = {
  id: string;
  target_id: string;
  enabled: boolean;
  base_points: number;
  first_blood_bonus: number;
  flag_regex?: string | null;
  dynamic_flag_url?: string | null;
  metadata_json?: Record<string, unknown> | null;
};

export type MitreMapping = {
  id: string;
  target_id: string;
  tactic_id: string;
  technique_id: string;
  subtechnique_id?: string | null;
  notes?: string | null;
};

export type ProxmoxMeta = {
  id: string;
  target_id: string;
  node_id?: string | null;
  vm_id?: number | null;
  ct_id?: number | null;
  os_type?: string | null;
  hostname?: string | null;
  ip_addresses?: string[] | null;
  tools_status?: string | null;
  tools_version?: string | null;
  cpu_count?: number | null;
  ram_mb?: number | null;
  disk_gb?: number | null;
  last_refresh?: string | null;
};

export type IcsMeta = {
  id: string;
  target_id: string;
  ics_type: string;
  address?: string | null;
  unit_id?: number | null;
  register_address?: number | null;
  data_type?: string | null;
  metadata_json?: Record<string, unknown> | null;
};

export const targets = {
  // CRUD
  list: () => apiFetch<Target[]>("/api/targets"),
  get: (id: string) => apiFetch<Target>(`/api/targets/${id}`),
  create: (payload: CreateTargetPayload) =>
    apiFetch<Target>("/api/targets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  update: (id: string, payload: UpdateTargetPayload) =>
    apiFetch<Target>(`/api/targets/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  remove: (id: string) =>
    apiFetch<{ status: string }>(`/api/targets/${id}`, {
      method: "DELETE",
    }),

  // INDUSTRIES
  getIndustries: (targetId: string) =>
    apiFetch<Industry[]>(`/api/targets/${targetId}/industries`),
  setIndustries: (targetId: string, ids: string[]) =>
    apiFetch<Target>(`/api/targets/${targetId}/industries`, {
      method: "PUT",
      body: JSON.stringify({ industry_ids: ids }),
    }),

  // SERVICES
  getServices: (targetId: string) =>
    apiFetch<TargetService[]>(`/api/targets/${targetId}/services`),
  addService: (
    targetId: string,
    payload: { service_id: string; port?: number; metadata_json?: object },
  ) =>
    apiFetch<Target>(`/api/targets/${targetId}/services`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteService: (targetId: string, tsId: string) =>
    apiFetch<{ status: string }>(
      `/api/targets/${targetId}/services/${tsId}`,
      {
        method: "DELETE",
      },
    ),

  // CVES
  getCves: (targetId: string) =>
    apiFetch<TargetCve[]>(`/api/targets/${targetId}/cves`),
  addCve: (targetId: string, cveId: string, notes?: string) =>
    apiFetch<Target>(`/api/targets/${targetId}/cves`, {
      method: "POST",
      body: JSON.stringify({ cve_id: cveId, notes }),
    }),
  deleteCve: (targetId: string, targetCveId: string) =>
    apiFetch<{ status: string }>(
      `/api/targets/${targetId}/cves/${targetCveId}`,
      { method: "DELETE" },
    ),

  // SCORING
  getScoring: (targetId: string) =>
    apiFetch<TargetScoring>(`/api/targets/${targetId}/scoring`),
  setScoring: (targetId: string, payload: Partial<TargetScoring>) =>
    apiFetch<Target>(`/api/targets/${targetId}/scoring`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // MITRE
  getMitre: (targetId: string) =>
    apiFetch<MitreMapping[]>(`/api/targets/${targetId}/mitre`),
  setMitre: (targetId: string, mappings: MitreMapping[]) =>
    apiFetch<Target>(`/api/targets/${targetId}/mitre`, {
      method: "PUT",
      body: JSON.stringify({
        mappings: mappings.map((m) => ({
          tactic_id: m.tactic_id,
          technique_id: m.technique_id,
          subtechnique_id: m.subtechnique_id,
          notes: m.notes,
        })),
      }),
    }),

  // PROXMOX
  getProxmox: (targetId: string) =>
    apiFetch<ProxmoxMeta>(`/api/targets/${targetId}/proxmox`),
  refreshProxmox: (targetId: string) =>
    apiFetch<Target>(`/api/targets/${targetId}/proxmox/refresh`, {
      method: "POST",
    }),

  // ICS
  getIcs: (targetId: string) =>
    apiFetch<IcsMeta>(`/api/targets/${targetId}/ics`),
  setIcs: (targetId: string, payload: Partial<IcsMeta>) =>
    apiFetch<Target>(`/api/targets/${targetId}/ics`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
