// frontend/lib/api/targets.ts

import { get, post, put, del } from "./client";

export type Target = {
  id: string;
  name: string;
  description?: string | null;
  target_type: string;
  latitude?: number | null;
  longitude?: number | null;
  is_active: boolean;
  org_id: string | null;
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

export type AddTargetCvePayload = {
  cve_id: string;
  notes?: string;
  cvss_score?: number;
  cvss_vector?: string;
  summary?: string;
};

export const targetsApi = {
  listTargets: () => get<Target[]>("/api/targets"),
  getTarget: (id: string) => get<Target>(`/api/targets/${id}`),
  createTarget: (payload: CreateTargetPayload) =>
    post<CreateTargetPayload, Target>("/api/targets", payload),
  updateTarget: (id: string, payload: UpdateTargetPayload) =>
    put<UpdateTargetPayload, Target>(`/api/targets/${id}`, payload),
  deleteTarget: (id: string) => del<{ status: string }>(`/api/targets/${id}`),

  // INDUSTRIES
  getIndustries: (targetId: string) =>
    get<Industry[]>(`/api/targets/${targetId}/industries`),
  setIndustries: (targetId: string, ids: string[]) =>
    put<{ industry_ids: string[] }, Target>(
      `/api/targets/${targetId}/industries`,
      { industry_ids: ids },
    ),

  // SERVICES
  getServices: (targetId: string) =>
    get<TargetService[]>(`/api/targets/${targetId}/services`),
  addService: (
    targetId: string,
    payload: { service_id: string; port?: number; metadata_json?: object },
  ) =>
    post<typeof payload, Target>(`/api/targets/${targetId}/services`, payload),
  deleteService: (targetId: string, targetServiceId: string) =>
    del<{ status: string }>(
      `/api/targets/${targetId}/services/${targetServiceId}`,
    ),

  // CVES
  getCves: (targetId: string) =>
    get<TargetCve[]>(`/api/targets/${targetId}/cves`),
  addCve: (targetId: string, payload: AddTargetCvePayload) =>
    post<AddTargetCvePayload, Target>(`/api/targets/${targetId}/cves`, payload),
  deleteCve: (targetId: string, targetCveId: string) =>
    del<{ status: string }>(`/api/targets/${targetId}/cves/${targetCveId}`),
};
