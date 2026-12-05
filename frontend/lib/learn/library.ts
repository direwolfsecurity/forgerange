// lib/learn/library.ts
//
// The Content library list: one row per pack, whether it is loaded on this
// server, offered by a release that was checked, or both. Filters (show
// loaded / new / updates / problems / hidden, type, repo, search) and sorts.
// Pure functions; nothing here talks to the backend.

import { type LibraryPack, type LibraryPreview, type PreviewPack } from "@/lib/api/learn";
import { typeLabel } from "@/lib/learn/browse";

export const UPLOADED = "Uploaded zip";

/** A pack a checked release offers, and the check it came from (for loading). */
export interface Offer {
  preview: LibraryPreview;
  pack: PreviewPack;
  /** "older" only comes from a release checked by hand: a way back to an older version. */
  kind: "new" | "update" | "older";
}

export interface LibraryRow {
  key: string;
  title: string;
  type: string;
  repo: string;
  /** Loaded on this server, or null. */
  loaded: LibraryPack | null;
  /** A newer version (or a new pack, or an older version checked by hand) that can be loaded, or null. */
  offer: Offer | null;
  /** A checked release has this pack with errors (can't be loaded). */
  broken: Offer | null;
}

export type ShowFilter = "all" | "loaded" | "new" | "updates" | "problems" | "hidden";

export const SHOW_LABEL: Record<ShowFilter, string> = {
  all: "All",
  loaded: "Installed",
  new: "New",
  updates: "Updates",
  problems: "Has problems",
  hidden: "Hidden",
};

export type LibrarySort = "status" | "title" | "type" | "released" | "loaded";

export const LIBRARY_SORT_LABEL: Record<LibrarySort, string> = {
  status: "Needs attention first",
  title: "Name, A to Z",
  type: "Type",
  released: "Release date, newest first",
  loaded: "Recently loaded",
};

export interface LibraryFilters {
  show: ShowFilter;
  type: string; // "all" or a pack type
  repo: string; // "all" or a repo label
  query: string;
}

export const NO_LIBRARY_FILTERS: LibraryFilters = { show: "all", type: "all", repo: "all", query: "" };

// ------------------------------------------------------------ versions and repos

/** "1.10.0" -> [1, 10, 0]. Anything else counts as 0.0.0, like the backend. */
export function versionParts(v: string | null | undefined): number[] {
  const m = /^(\d+)\.(\d+)\.(\d+)$/.exec(v ?? "");
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : [0, 0, 0];
}

export function compareVersions(a: string | null | undefined, b: string | null | undefined): number {
  const x = versionParts(a);
  const y = versionParts(b);
  for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return 0;
}

/** The repo a loaded pack came from ("Uploaded zip" for a zip). */
export function loadedRepo(p: LibraryPack, defaultRepo: string): string {
  if (p.source !== "github") return UPLOADED;
  const at = p.source_ref.indexOf("@");
  return at === -1 ? defaultRepo : p.source_ref.slice(0, at);
}

/** The repo a check came from ("Uploaded zip" for a zip). */
export function previewRepo(p: LibraryPreview, defaultRepo: string): string {
  if (p.source !== "github") return UPLOADED;
  const at = p.source_ref.indexOf("@");
  return at === -1 ? defaultRepo : p.source_ref.slice(0, at);
}

/** "tags/v1.2.0" -> "v1.2.0", "heads/main" -> "main". */
export function refLabel(ref: string): string {
  return ref.replace(/^(tags|heads)\//, "");
}

/** What a check is called on the page: "v1.2.0" or "teacherb/learn: main" or the zip's name. */
export function previewLabel(p: LibraryPreview, defaultRepo: string): string {
  if (p.source !== "github") return p.source_ref;
  const repo = previewRepo(p, defaultRepo);
  const ref = refLabel(p.source_ref.slice(p.source_ref.indexOf("@") + 1));
  return repo === defaultRepo ? ref : `${repo}: ${ref}`;
}

// ------------------------------------------------------------ rows

/**
 * One row per pack key. A check's statuses were worked out when it ran, so
 * they are worked out again here against what is loaded now (a pack loaded a
 * minute ago is no longer "new"). A pack id loaded from one repo is never
 * offered from another repo; an uploaded zip may replace anything (offline).
 */
export function buildRows(
  packs: LibraryPack[],
  previews: LibraryPreview[],
  defaultRepo: string,
  /** source_refs of the automatic "newest release" checks; any other check was picked by hand. */
  latest: string[] = [],
): LibraryRow[] {
  const rows = new Map<string, LibraryRow>();
  for (const p of packs) {
    rows.set(p.key, {
      key: p.key,
      title: p.title,
      type: p.type,
      repo: loadedRepo(p, defaultRepo),
      loaded: p,
      offer: null,
      broken: null,
    });
  }

  for (const preview of previews) {
    const from = previewRepo(preview, defaultRepo);
    const byHand = !latest.includes(preview.source_ref);
    for (const pack of preview.packs) {
      let row = rows.get(pack.key);
      if (row?.loaded && preview.source === "github" && row.repo !== from) continue; // someone else's id
      if (pack.errors.length > 0 || pack.status === "invalid") {
        const offer: Offer = { preview, pack, kind: "new" };
        if (!row) {
          row = { key: pack.key, title: pack.title, type: pack.type ?? "", repo: from, loaded: null, offer: null, broken: null };
          rows.set(pack.key, row);
        }
        // Only worth showing when it is newer than what is loaded.
        if (!row.loaded || compareVersions(pack.version, row.loaded.version) > 0) row.broken ??= offer;
        continue;
      }

      const diff = row?.loaded ? compareVersions(pack.version, row.loaded.version) : 1;
      if (diff === 0 || (diff < 0 && !byHand)) continue; // nothing to load
      const offer: Offer = { preview, pack, kind: !row?.loaded ? "new" : diff > 0 ? "update" : "older" };
      if (!row) {
        row = { key: pack.key, title: pack.title, type: pack.type ?? "", repo: from, loaded: null, offer: null, broken: null };
        rows.set(pack.key, row);
      }
      // A newer version beats a way back; among the same kind, the higher version wins.
      const better =
        !row.offer ||
        (row.offer.kind === "older" && offer.kind !== "older") ||
        (row.offer.kind === offer.kind && compareVersions(pack.version, row.offer.pack.version) > 0);
      if (better) row.offer = offer;
    }
  }

  // A broken copy is old news when a good copy at least as new is offered.
  for (const row of rows.values()) {
    if (row.broken && row.offer && row.offer.kind !== "older" && compareVersions(row.offer.pack.version, row.broken.pack.version) >= 0) row.broken = null;
    if (!row.loaded && row.offer) {
      row.title = row.offer.pack.title;
      row.type = row.offer.pack.type ?? row.type;
    }
  }
  return [...rows.values()];
}

export function isNewRow(r: LibraryRow): boolean {
  return !r.loaded && r.offer !== null;
}

export function hasUpdate(r: LibraryRow): boolean {
  return r.loaded !== null && r.offer?.kind === "update";
}

/** Can't be loaded, or names framework items this server doesn't have. */
export function hasProblems(r: LibraryRow): boolean {
  return r.broken !== null || (r.offer?.pack.unknown_refs.length ?? 0) > 0;
}

export function rowMatches(r: LibraryRow, show: ShowFilter): boolean {
  switch (show) {
    case "all":
      return true;
    case "loaded":
      return r.loaded !== null;
    case "new":
      return isNewRow(r);
    case "updates":
      return hasUpdate(r);
    case "problems":
      return hasProblems(r);
    case "hidden":
      return r.loaded !== null && !r.loaded.active;
  }
}

export function showCounts(rows: LibraryRow[]): Record<ShowFilter, number> {
  const out = { all: 0, loaded: 0, new: 0, updates: 0, problems: 0, hidden: 0 };
  for (const r of rows) for (const k of Object.keys(out) as ShowFilter[]) if (rowMatches(r, k)) out[k]++;
  return out;
}

function searchText(r: LibraryRow): string[] {
  const out = [r.title, r.key, typeLabel(r.type)];
  if (r.loaded) out.push(r.loaded.summary, r.loaded.publisher, ...r.loaded.tags, ...r.loaded.authors, ...r.loaded.frameworks);
  if (r.offer?.pack.publisher) out.push(r.offer.pack.publisher);
  return out.filter(Boolean);
}

export function filterRows(rows: LibraryRow[], f: LibraryFilters): LibraryRow[] {
  const q = f.query.trim().toLowerCase();
  return rows.filter(
    (r) =>
      rowMatches(r, f.show) &&
      (f.type === "all" || r.type === f.type) &&
      (f.repo === "all" || r.repo === f.repo) &&
      (!q || searchText(r).some((s) => s.toLowerCase().includes(q))),
  );
}

export function hasLibraryFilters(f: LibraryFilters): boolean {
  return f.show !== "all" || f.type !== "all" || f.repo !== "all" || f.query.trim() !== "";
}

/** The release date shown for a row: the offered version's, else the loaded one's. */
export function rowReleased(r: LibraryRow): string | null {
  return r.offer?.pack.released ?? r.loaded?.released ?? r.broken?.pack.released ?? null;
}

/** Needs attention first: updates, new, problems, then loaded, then hidden. */
function attentionRank(r: LibraryRow): number {
  if (hasUpdate(r)) return 0;
  if (isNewRow(r)) return 1;
  if (hasProblems(r)) return 2;
  if (r.loaded?.active) return 3;
  return 4;
}

const time = (s: string | null | undefined) => (s ? Date.parse(s) || 0 : 0);

export function sortRows(rows: LibraryRow[], key: LibrarySort): LibraryRow[] {
  const list = [...rows];
  const byTitle = (a: LibraryRow, b: LibraryRow) => a.title.localeCompare(b.title);
  switch (key) {
    case "title":
      return list.sort(byTitle);
    case "type":
      return list.sort((a, b) => typeLabel(a.type).localeCompare(typeLabel(b.type)) || byTitle(a, b));
    case "released":
      return list.sort((a, b) => time(rowReleased(b)) - time(rowReleased(a)) || byTitle(a, b));
    case "loaded":
      return list.sort((a, b) => time(b.loaded?.loaded_at) - time(a.loaded?.loaded_at) || byTitle(a, b));
    case "status":
      return list.sort((a, b) => attentionRank(a) - attentionRank(b) || byTitle(a, b));
  }
}

/** Every type and repo in the rows, for the filter menus. */
export function rowOptions(rows: LibraryRow[]): { types: string[]; repos: string[] } {
  const types = [...new Set(rows.map((r) => r.type).filter(Boolean))].sort((a, b) =>
    typeLabel(a).localeCompare(typeLabel(b)),
  );
  const repos = [...new Set(rows.map((r) => r.repo))].sort((a, b) => a.localeCompare(b));
  return { types, repos };
}
