// frontend/lib/api/orgs.ts
import { get, post, put, del } from "./client";
import type { Organization } from "../types";

export interface CreateOrganization {
  name: string;
  description?: string | null;
  is_active?: boolean;
}

export interface UpdateOrganization {
  name?: string;
  description?: string | null;
  is_active?: boolean;
}

export const orgsApi = {
  listOrgs: () => get<Organization[]>("/api/orgs"),

  getOrg: (id: string) =>
    get<Organization>(`/api/orgs/${id}`),

  createOrg: (data: CreateOrganization) =>
    post<CreateOrganization, Organization>("/api/orgs", data),

  updateOrg: (id: string, data: UpdateOrganization) =>
    put<UpdateOrganization, Organization>(`/api/orgs/${id}`, data),

  deleteOrg: (id: string) =>
    del<void>(`/api/orgs/${id}`),
};
