// lib/api/frameworkCatalogs.ts
//
// MITRE catalogs, your own CSV frameworks, and the Sync button (/api/frameworks).
// Types mirror app/schemas/framework_catalogs.py.

import { apiFetch, del, get, post } from "./client";

export interface SyncSample {
  id: string;
  name: string;
  kind: string;
}

export interface SyncSummary {
  version_from?: string | null;
  version_to?: string;
  items?: number;
  links?: number;
  kinds?: Record<string, number>;
  added?: number;
  changed?: number;
  unchanged?: number;
  retired?: number;
  gone?: number;
  first_load?: boolean;
  samples?: Record<"added" | "changed" | "retired" | "gone", SyncSample[]>;
}

export interface FrameworkSync {
  id: string;
  framework_key: string;
  source: "online" | "upload";
  source_detail: string;
  version: string | null;
  status: "checked" | "applied" | "failed" | "replaced";
  summary: SyncSummary;
  error: string | null;
  created_at: string;
  applied_at: string | null;
  by: string | null;
}

export interface FrameworkCatalog {
  key: string;
  name: string;
  description: string | null;
  version: string | null;
  items: number;
  kinds: Record<string, number>;
  where: string;
  upload_hint: string;
  /** Your own framework, loaded from a CSV (no online source). */
  custom: boolean;
  last_applied_at: string | null;
  pending: FrameworkSync | null;
  last_failed: FrameworkSync | null;
}

export interface FrameworkItemRow {
  ref: string;
  external_id: string;
  kind: string;
  name: string;
  url: string | null;
  parent: string | null;
  platforms: string[];
  domains: string[];
  deprecated: boolean;
  revoked: boolean;
  in_latest: boolean;
}

export interface FrameworkLinkRow {
  kind: string;
  ref: string;
  name: string | null;
  note: string;
}

export interface FrameworkItemDetail extends FrameworkItemRow {
  description: string;
  extra: Record<string, unknown>;
  first_version: string | null;
  last_version: string | null;
  links_out: FrameworkLinkRow[];
  links_in: FrameworkLinkRow[];
  links_truncated: boolean;
}

export const frameworkCatalogsApi = {
  listFrameworkCatalogs: () =>
    get<{ catalogs: FrameworkCatalog[]; can_sync: boolean }>("/api/frameworks/catalogs"),
  checkFrameworkOnline: (key: string) =>
    post<Record<string, never>, FrameworkSync>(`/api/frameworks/catalogs/${key}/check`, {}),
  checkFrameworkUpload: (key: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return apiFetch<FrameworkSync>(`/api/frameworks/catalogs/${key}/upload`, { method: "POST", body: form });
  },
  addCustomFramework: (body: { key: string; name: string; description?: string }) =>
    post<{ key: string; name: string; description?: string }, FrameworkCatalog>("/api/frameworks/custom", body),
  deleteCustomFramework: (key: string) => del<void>(`/api/frameworks/custom/${encodeURIComponent(key)}`),
  applyFrameworkSync: (syncId: string) =>
    post<Record<string, never>, FrameworkSync>(`/api/frameworks/syncs/${syncId}/apply`, {}),
  listFrameworkSyncs: (key?: string) =>
    get<FrameworkSync[]>(`/api/frameworks/syncs${key ? `?key=${encodeURIComponent(key)}` : ""}`),
  listFrameworkItems: (
    key: string,
    opts: { q?: string; kind?: string; includeRetired?: boolean; limit?: number; offset?: number } = {},
  ) => {
    const qs = new URLSearchParams();
    if (opts.q) qs.set("q", opts.q);
    if (opts.kind) qs.set("kind", opts.kind);
    if (opts.includeRetired) qs.set("include_retired", "true");
    qs.set("limit", String(opts.limit ?? 50));
    qs.set("offset", String(opts.offset ?? 0));
    return get<{ items: FrameworkItemRow[]; total: number }>(`/api/frameworks/catalogs/${key}/items?${qs}`);
  },
  getFrameworkItem: (key: string, externalId: string) =>
    get<FrameworkItemDetail>(
      `/api/frameworks/catalogs/${key}/items/${encodeURIComponent(externalId)}`,
    ),
};

// "sub-technique" -> "Sub-techniques"; used for kind counts and filters.
export function kindLabel(kind: string, count = 2): string {
  const words = kind.replace(/-/g, " ").replace(/^sub /, "sub-");
  const plural =
    count === 1 || words === "software"
      ? words
      : words.endsWith("y")
        ? `${words.slice(0, -1)}ies`
        : words === "analysis"
          ? "analyses"
          : `${words}s`;
  return plural.charAt(0).toUpperCase() + plural.slice(1);
}
