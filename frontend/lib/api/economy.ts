// lib/api/economy.ts
//
// The ClassCoin economy (app/routes/economy.py): Play > Economy opens a
// resource signed in, Range > Economy connects the servers. The browser never
// sees a resource server's token.

import { del, get, post, put } from "./client";

export interface EconomyResource {
  id: string;
  name: string;
  label: string;
  unit: string | null;
}

export interface MyEconomy {
  resources: EconomyResource[];
  wallet_linked: boolean;
}

export interface EconomySync {
  ok: boolean;
  error: string | null;
  by: string;
  players?: number;
  added?: number;
  changed?: number;
  skipped?: { alias: string; reason: string }[];
  not_in_list?: string[];
  same_handle?: string[];
}

export interface EconomyAdminResource extends EconomyResource {
  public_url: string;
  status: {
    error: string | null;
    paused?: boolean;
    height?: number;
    items?: { name: string; state: string }[];
  };
  last_sync: EconomySync | null;
  last_sync_at: string | null;
}

export interface EconomyAdmin {
  resources: EconomyAdminResource[];
  players: number;
  wallets_linked: number;
}

export const economyApi = {
  myEconomy: () => get<MyEconomy>("/api/economy"),
  openEconomyResource: (id: string) =>
    post<Record<string, never>, { url: string }>(`/api/economy/resources/${id}/open`, {}),
  economyAdmin: () => get<EconomyAdmin>("/api/economy/admin"),
  connectEconomy: (connection: unknown) =>
    put<{ connection: unknown }, EconomyAdmin>("/api/economy/connection", { connection }),
  disconnectEconomy: () => del<null>("/api/economy/connection"),
  syncEconomy: () => post<Record<string, never>, EconomyAdmin>("/api/economy/sync", {}),
  addEconomyRig: (id: string, rigId: string) =>
    post<{ rig_id: string }, { command: string }>(`/api/economy/resources/${id}/rigs`, { rig_id: rigId }),
};
