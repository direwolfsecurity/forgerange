// lib/api/proxmox.ts
import { get, post, put, del } from "./client";
import type { ProxmoxNode } from "../types";

export interface PracticeNodeSettings {
  practice_labs?: boolean;
  practice_pool?: string;
  practice_bridge_first?: number;
  practice_bridge_count?: number;
  practice_max_labs?: number;
  practice_max_starting?: number;
}

interface CreateProxmoxNode extends PracticeNodeSettings {
  name?: string | null;
  ip_address: string;
  api_url: string;
  username: string;
  password: string;
  max_concurrent_sessions?: number;
}

interface UpdateProxmoxNode extends PracticeNodeSettings {
  name?: string | null;
  ip_address?: string;
  api_url?: string;
  username?: string;
  password?: string;
  status?: string;
  max_concurrent_sessions?: number;
}

interface TestResult {
  detail: string;
  status: string;
  pinned: boolean;
  observed_fingerprint: string | null;
}

export const proxmoxApi = {
  listProxmoxNodes: () =>
    get<ProxmoxNode[]>("/api/proxmox"),

  getProxmoxNode: (id: string) =>
    get<ProxmoxNode>(`/api/proxmox/${id}`),

  createProxmoxNode: (data: CreateProxmoxNode) =>
    post<CreateProxmoxNode, ProxmoxNode>("/api/proxmox", data),

  updateProxmoxNode: (id: string, data: UpdateProxmoxNode) =>
    put<UpdateProxmoxNode, ProxmoxNode>(`/api/proxmox/${id}`, data),

  deleteProxmoxNode: (id: string) =>
    del<void>(`/api/proxmox/${id}`),

  testProxmoxNode: (id: string) =>
    post<undefined, TestResult>(`/api/proxmox/${id}/test`),

  // Pin the certificate the admin confirmed. The server refuses if the node
  // now presents a different one.
  trustProxmoxCertificate: (id: string, fingerprint: string) =>
    post<{ fingerprint: string }, { detail: string; tls_fingerprint: string }>(
      `/api/proxmox/${id}/trust-certificate`,
      { fingerprint }
    ),

  forgetProxmoxCertificate: (id: string) =>
    del<{ detail: string }>(`/api/proxmox/${id}/trust-certificate`),
};
