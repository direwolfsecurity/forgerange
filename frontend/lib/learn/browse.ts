// lib/learn/browse.ts
//
// The Learn page's "streaming service" view: genres (one per pack type that
// has packs), shelves (Continue, New, Recently played), sorting and filters.
// Pure functions over the packs list; nothing here talks to the backend.

import { TYPE_LABEL, type LearnPack, type PackLevel } from "@/lib/api/learn";

/** A pack counts as "New" for this many days after it was first loaded. */
export const NEW_DAYS = 14;

export type SortKey = "suggested" | "new" | "recent" | "title" | "shortest";

export const SORT_LABEL: Record<SortKey, string> = {
  suggested: "Suggested",
  new: "Newest",
  recent: "Recently played",
  title: "A to Z",
  shortest: "Shortest first",
};

export type StatusFilter = "all" | "todo" | "open" | "done";

export const STATUS_LABEL: Record<StatusFilter, string> = {
  all: "Any",
  todo: "Not started",
  open: "In progress",
  done: "Done",
};

export interface Filters {
  query: string;
  status: StatusFilter;
  level: PackLevel | "all";
  tag: string | "all";
}

export const NO_FILTERS: Filters = { query: "", status: "all", level: "all", tag: "all" };

export interface Genre {
  type: string;
  label: string;
  count: number;
}

/** "flashcards" -> "Flash cards" when known, else "Some type" from the key. */
export function typeLabel(type: string): string {
  if (TYPE_LABEL[type]) return TYPE_LABEL[type];
  const words = type.replace(/[-_]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** One genre per pack type that has packs. Known types first, then A to Z. */
export function genres(packs: LearnPack[]): Genre[] {
  const counts = new Map<string, number>();
  for (const p of packs) counts.set(p.type, (counts.get(p.type) ?? 0) + 1);
  const known = Object.keys(TYPE_LABEL);
  const rank = (t: string) => (known.includes(t) ? known.indexOf(t) : known.length);
  return [...counts.entries()]
    .map(([type, count]) => ({ type, label: typeLabel(type), count }))
    .sort((a, b) => rank(a.type) - rank(b.type) || a.label.localeCompare(b.label));
}

export function isNew(p: LearnPack, now: number = Date.now()): boolean {
  return now - Date.parse(p.added_at) < NEW_DAYS * 24 * 3600 * 1000;
}

export function status(p: LearnPack): Exclude<StatusFilter, "all"> {
  if (p.mine.open_attempt_id) return "open";
  if (p.mine.done) return "done";
  return "todo";
}

/** Every tag used by these packs, A to Z. */
export function allTags(packs: LearnPack[]): string[] {
  return [...new Set(packs.flatMap((p) => p.tags))].sort((a, b) => a.localeCompare(b));
}

const LEVEL_RANK: Record<string, number> = { intro: 0, core: 1, advanced: 2 };
const time = (s: string | null) => (s ? Date.parse(s) : 0);

/** Suggested: started first, then not tried (easiest first), then done (lowest best score first). */
function suggestedRank(p: LearnPack): number {
  return { open: 0, todo: 1, done: 2 }[status(p)];
}

export function sortPacks(packs: LearnPack[], key: SortKey): LearnPack[] {
  const list = [...packs];
  const byTitle = (a: LearnPack, b: LearnPack) => a.title.localeCompare(b.title);
  switch (key) {
    case "new":
      return list.sort((a, b) => time(b.added_at) - time(a.added_at) || byTitle(a, b));
    case "recent":
      return list.sort((a, b) => time(b.mine.last_played_at) - time(a.mine.last_played_at) || byTitle(a, b));
    case "title":
      return list.sort(byTitle);
    case "shortest":
      return list.sort((a, b) => a.minutes - b.minutes || byTitle(a, b));
    case "suggested":
      return list.sort(
        (a, b) =>
          suggestedRank(a) - suggestedRank(b) ||
          (LEVEL_RANK[a.level] ?? 9) - (LEVEL_RANK[b.level] ?? 9) ||
          (a.mine.best ?? 0) - (b.mine.best ?? 0) ||
          byTitle(a, b),
      );
  }
}

export function filterPacks(packs: LearnPack[], f: Filters): LearnPack[] {
  const q = f.query.trim().toLowerCase();
  return packs.filter(
    (p) =>
      (f.status === "all" || status(p) === f.status) &&
      (f.level === "all" || p.level === f.level) &&
      (f.tag === "all" || p.tags.includes(f.tag)) &&
      (!q || [p.title, p.summary, ...p.tags].some((s) => s.toLowerCase().includes(q))),
  );
}

export function hasFilters(f: Filters): boolean {
  return f.query.trim() !== "" || f.status !== "all" || f.level !== "all" || f.tag !== "all";
}

/** The shelves on the "All" page, top to bottom. Empty shelves are left out by the page. */
export function shelves(packs: LearnPack[], now: number = Date.now()) {
  const open = packs.filter((p) => status(p) === "open");
  return {
    continue: sortPacks(open, "recent"),
    fresh: sortPacks(
      packs.filter((p) => isNew(p, now)),
      "new",
    ),
    recent: sortPacks(
      packs.filter((p) => p.mine.last_played_at && status(p) !== "open"),
      "recent",
    ).slice(0, 12),
  };
}
