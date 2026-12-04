"use client";

// Learn: activities in the browser (flash cards, packet capture exercises), laid out like a
// streaming service. Genres across the top (one per kind of activity that has packs), shelves
// on the "All" page (Continue, New, Recently played, then one per kind), and a sortable,
// filterable grid for one kind. Every pack can be done again as often as you like.

import { Suspense, useEffect, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Search } from "lucide-react";

import { api } from "@/lib/api";
import { LEVEL_LABEL, type LearnPack, type PackLevel } from "@/lib/api/learn";
import {
  NO_FILTERS,
  SORT_LABEL,
  STATUS_LABEL,
  allTags,
  filterPacks,
  genres,
  hasFilters,
  shelves,
  sortPacks,
  type Filters,
  type SortKey,
  type StatusFilter,
} from "@/lib/learn/browse";
import { PackTile } from "@/components/learn/PackTile";
import { Shelf } from "@/components/learn/Shelf";
import { cn } from "@/lib/utils";

const ALL = "all";

export default function LearnPage() {
  return (
    <Suspense fallback={<p className="p-6 text-sm text-comp-text-dim">Loading…</p>}>
      <LearnBrowse />
    </Suspense>
  );
}

function LearnBrowse() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const genre = params.get("type") ?? ALL;

  const [packs, setPacks] = useState<LearnPack[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [sort, setSort] = useState<SortKey>("suggested");

  useEffect(() => {
    api
      .listLearnPacks()
      .then((p) => setPacks(p ?? []))
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load activities"));
  }, []);

  const genreList = useMemo(() => genres(packs ?? []), [packs]);
  const inGenre = useMemo(
    () => (packs ?? []).filter((p) => genre === ALL || p.type === genre),
    [packs, genre],
  );
  const tags = useMemo(() => allTags(inGenre), [inGenre]);
  const grid = useMemo(() => sortPacks(filterPacks(inGenre, filters), sort), [inGenre, filters, sort]);
  const shelf = useMemo(() => shelves(packs ?? []), [packs]);

  function pick(type: string) {
    const q = new URLSearchParams(params.toString());
    if (type === ALL) q.delete("type");
    else q.set("type", type);
    setFilters((f) => ({ ...f, tag: "all" }));
    router.replace(q.size ? `${pathname}?${q}` : pathname, { scroll: false });
  }

  // "All" with no search, filter or sort shows shelves; anything else shows one grid.
  const showShelves = genre === ALL && !hasFilters(filters) && sort === "suggested";

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Learn</h1>
          <p className="mt-1 max-w-2xl text-sm text-comp-text-dim">
            Short activities you do in the browser. Play them as often as you like: your best and latest scores are
            kept. Hands-on labs are under Practice; events are under Compete.
          </p>
        </div>
        <label className="relative w-full sm:w-72">
          <span className="sr-only">Search activities</span>
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-comp-text-faint" aria-hidden />
          <input
            value={filters.query}
            onChange={(e) => setFilters({ ...filters, query: e.target.value })}
            placeholder="Search titles and topics"
            className="w-full rounded-sm border border-comp-line bg-comp-panel py-2 pl-8 pr-3 text-sm placeholder:text-comp-text-faint focus:border-comp-line-strong focus:outline-none"
          />
        </label>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {packs === null && !error && <p className="text-sm text-comp-text-dim">Loading…</p>}
      {packs?.length === 0 && (
        <p className="text-sm text-comp-text-dim">Nothing here yet. Your teacher adds activities in the Content library.</p>
      )}

      {packs && packs.length > 0 && (
        <>
          {/* Genres */}
          <nav className="flex gap-1 overflow-x-auto border-b border-comp-line" aria-label="Kinds of activity">
            {[{ type: ALL, label: "All", count: packs.length }, ...genreList].map((g) => (
              <button
                key={g.type}
                type="button"
                onClick={() => pick(g.type)}
                aria-current={genre === g.type ? "page" : undefined}
                className={cn(
                  "-mb-px whitespace-nowrap border-b-2 px-4 py-2.5 text-sm transition",
                  genre === g.type
                    ? "border-comp-text font-semibold text-comp-text"
                    : "border-transparent text-comp-text-dim hover:text-comp-text",
                )}
              >
                {g.label}
                <span className="ml-2 font-comp-mono text-xs text-comp-text-faint">{g.count}</span>
              </button>
            ))}
          </nav>

          {/* Sort and filters */}
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
            <Select label="Sort" value={sort} onChange={(v) => setSort(v as SortKey)} options={SORT_LABEL} />
            <Chips
              label="Show"
              value={filters.status}
              options={STATUS_LABEL}
              onChange={(v) => setFilters({ ...filters, status: v as StatusFilter })}
            />
            <Chips
              label="Level"
              value={filters.level}
              options={{ all: "Any", ...LEVEL_LABEL }}
              onChange={(v) => setFilters({ ...filters, level: v as PackLevel | "all" })}
            />
            {tags.length > 0 && (
              <Select
                label="Topic"
                value={filters.tag}
                onChange={(v) => setFilters({ ...filters, tag: v })}
                options={{ all: "Any topic", ...Object.fromEntries(tags.map((t) => [t, t])) }}
              />
            )}
            {(hasFilters(filters) || sort !== "suggested") && (
              <button
                type="button"
                onClick={() => {
                  setFilters(NO_FILTERS);
                  setSort("suggested");
                }}
                className="text-xs text-comp-text-dim underline-offset-2 hover:text-comp-text hover:underline"
              >
                Clear
              </button>
            )}
          </div>

          {showShelves ? (
            <div className="space-y-8">
              <Shelf label="Continue where you left off" packs={shelf.continue} />
              <Shelf label="New" packs={shelf.fresh} />
              <Shelf label="Recently played" packs={shelf.recent} />
              {genreList.map((g) => (
                <Shelf
                  key={g.type}
                  label={g.label}
                  packs={sortPacks(
                    packs.filter((p) => p.type === g.type),
                    "suggested",
                  )}
                  onSeeAll={() => pick(g.type)}
                />
              ))}
            </div>
          ) : grid.length === 0 ? (
            <p className="text-sm text-comp-text-dim">Nothing matches. Try clearing the filters.</p>
          ) : (
            <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(15rem,1fr))]">
              {grid.map((p) => (
                <PackTile key={p.id} pack={p} />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Chips({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (v: string) => void;
}) {
  return (
    <div className="flex items-center gap-2" role="group" aria-label={label}>
      <span className="text-xs text-comp-text-faint">{label}</span>
      <div className="flex gap-1">
        {Object.entries(options).map(([k, text]) => (
          <button
            key={k}
            type="button"
            onClick={() => onChange(k)}
            aria-pressed={value === k}
            className={cn(
              "rounded-sm border px-2 py-1 text-xs transition",
              value === k
                ? "border-comp-line-strong bg-comp-panel-alt text-comp-text"
                : "border-transparent text-comp-text-dim hover:text-comp-text",
            )}
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (v: string) => void;
}) {
  return (
    <label className="flex items-center gap-2">
      <span className="text-xs text-comp-text-faint">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-sm border border-comp-line bg-comp-panel px-2 py-1 text-xs text-comp-text focus:border-comp-line-strong focus:outline-none"
      >
        {Object.entries(options).map(([k, text]) => (
          <option key={k} value={k}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
