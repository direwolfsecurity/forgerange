// lib/api/proxmox.ts
import { get, post, put, del } from "./client";
import type { ProxmoxNode } from "../types";

interface CreateProxmoxNode {
  name?: string | null;
  ip_address: string;
  api_url: string;
  username: string;
  password: string;
  max_concurrent_sessions?: number;
}

interface UpdateProxmoxNode {
  name?: string | null;
  ip_address?: string;
  api_url?: string;
  username?: string;
  password?: string;
  status?: string;
  max_concurrent_sessions?: number;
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
    post<undefined, { detail: string; status: string }>(`/api/proxmox/${id}/test`),
};
