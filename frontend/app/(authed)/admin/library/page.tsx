"use client";

// Content library: the learning packs on this server, for every class.
// Get packs from a release or branch of a learn repo on GitHub (Dire
// Wolf's, or one an admin added), or upload the release zip when the
// server is offline. Hiding a pack keeps everyone's progress; showing it
// again brings it back.
//
// One list holds every pack: the loaded ones, and the ones a checked
// release offers. The page checks the newest release of every repo on its
// own (once every half hour per browser tab), so "New" and "Updates" are
// filled in without a click. Filter by what needs doing, type, repo or
// words, and sort, so the list stays short however many packs there are.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RefreshCw, Search, Upload, X } from "lucide-react";

import { api } from "@/lib/api";
import { licenseLabel, releasedOn } from "@/components/learn/PackCredits";
import { Chips, Select } from "@/components/learn/BrowseControls";
import { LEVEL_LABEL, type LearnRelease, type LearnSource, type LibraryPack, type LibraryPreview } from "@/lib/api/learn";
import { typeLabel } from "@/lib/learn/browse";
import {
  LIBRARY_SORT_LABEL,
  NO_LIBRARY_FILTERS,
  SHOW_LABEL,
  UPLOADED,
  buildRows,
  filterRows,
  hasLibraryFilters,
  hasUpdate,
  isNewRow,
  previewLabel,
  refLabel,
  rowOptions,
  showCounts,
  sortRows,
  type LibraryFilters,
  type LibraryRow,
  type LibrarySort,
} from "@/lib/learn/library";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Button } from "@/components/ui/button";

const ADD_REPO = "__add__";
const CHECKS_KEY = "forgerange.library.checks";
const RECHECK_MS = 30 * 60 * 1000;

interface Checks {
  at: number; // when the newest releases were last checked
  latest: string[]; // source_refs that "Check for updates" made; the rest were checked by hand
  previews: LibraryPreview[];
  errors: { repo: string; detail: string }[];
}

function readChecks(): Checks | null {
  try {
    const raw = sessionStorage.getItem(CHECKS_KEY);
    const saved = raw ? (JSON.parse(raw) as Checks) : null;
    return saved && Array.isArray(saved.previews) && Array.isArray(saved.latest) ? saved : null;
  } catch {
    return null;
  }
}

function saveChecks(c: Checks) {
  try {
    sessionStorage.setItem(CHECKS_KEY, JSON.stringify(c));
  } catch {
    // Storage full or blocked: the page still works, it just checks again next time.
  }
}

function cleanError(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

function when(iso: string): string {
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", year: "numeric" });
}

function minutesAgo(at: number): string {
  const m = Math.round((Date.now() - at) / 60000);
  return m < 1 ? "just now" : m === 1 ? "1 minute ago" : `${m} minutes ago`;
}

// "v1.2.0" for the default repo, "teacherb/learn: add-http-packs" for an added one.
function origin(p: LibraryPack, defaultRepo: string): string {
  if (p.source !== "github") return p.source_ref;
  const at = p.source_ref.indexOf("@");
  const from = at === -1 ? defaultRepo : p.source_ref.slice(0, at);
  const ref = refLabel(at === -1 ? p.source_ref : p.source_ref.slice(at + 1));
  return from === defaultRepo ? ref : `${from}: ${ref}`;
}

export default function ContentLibraryPage() {
  const { capabilities } = useAppShell();
  const canRead = capabilities.includes("*") || capabilities.includes("content:read");

  const [repo, setRepo] = useState("");
  const [packs, setPacks] = useState<LibraryPack[]>([]);
  const [canManage, setCanManage] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [sources, setSources] = useState<LearnSource[]>([]);
  const [source, setSource] = useState("");
  const [adding, setAdding] = useState(false);
  const [newRepo, setNewRepo] = useState("");
  const [releases, setReleases] = useState<LearnRelease[] | null>(null);
  const [ref, setRef] = useState("");
  const [checks, setChecks] = useState<Checks | null>(null);
  const [checking, setChecking] = useState(false);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [getError, setGetError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const [filters, setFilters] = useState<LibraryFilters>(NO_LIBRARY_FILTERS);
  const [sort, setSort] = useState<LibrarySort>("status");

  const load = useCallback(async () => {
    try {
      const lib = await api.getLearnLibrary();
      setRepo(lib.repo);
      setPacks(lib.packs);
      setCanManage(lib.can_manage);
      setSources(lib.sources);
      setSource((current) => current || lib.repo);
      setError(null);
    } catch (err) {
      setError(cleanError(err, "Could not load the library"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (canRead) void load();
    else setLoading(false);
  }, [canRead, load]);

  function keepChecks(next: Checks) {
    setChecks(next);
    saveChecks(next);
  }

  // The newest release of every repo, in one call. Manual checks (a branch,
  // an uploaded zip) are kept beside them.
  const checkLatest = useCallback(async () => {
    setChecking(true);
    try {
      const latest = await api.checkLatestLearn();
      const fresh = new Set(latest.previews.map((p) => p.source_ref));
      const manual = (readChecks()?.previews ?? []).filter((p) => !fresh.has(p.source_ref));
      const next = {
        at: Date.now(),
        latest: [...fresh],
        previews: [...latest.previews, ...manual],
        errors: latest.errors,
      };
      setChecks(next);
      saveChecks(next);
    } catch (err) {
      setChecks((c) => ({
        at: Date.now(),
        latest: c?.latest ?? [],
        previews: c?.previews ?? [],
        errors: [{ repo: "GitHub", detail: cleanError(err, "Could not check for updates") }],
      }));
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    if (!canManage) return;
    const saved = readChecks();
    if (saved) setChecks(saved);
    if (!saved || Date.now() - saved.at > RECHECK_MS) void checkLatest();
  }, [canManage, checkLatest]);

  useEffect(() => {
    if (!canManage || !source) return;
    let stale = false;
    api
      .listLearnReleases(source)
      .then((r) => {
        if (stale) return;
        setReleases(r);
        setRef(r[0]?.ref ?? "");
      })
      .catch((err) => {
        if (stale) return;
        setReleases([]);
        setGetError(cleanError(err, "Could not list releases"));
      });
    return () => {
      stale = true;
    };
  }, [canManage, source]);

  // A new repo: forget the old one's releases, then the effect lists the new ones.
  function changeSource(next: string) {
    if (next === source) return;
    setReleases(null);
    setRef("");
    setSource(next);
  }

  function pickSource(value: string) {
    setGetError(null);
    if (value === ADD_REPO) {
      setAdding(true);
      return;
    }
    setAdding(false);
    changeSource(value);
  }

  async function addRepo() {
    if (!newRepo.trim()) return;
    setBusy("Adding…");
    setGetError(null);
    try {
      const added = await api.addLearnSource(newRepo.trim());
      setSources((list) => [...list, added]);
      changeSource(added.repo);
      setNewRepo("");
      setAdding(false);
      void checkLatest(); // show what the new repo offers
    } catch (err) {
      setGetError(cleanError(err, "Could not add the repo"));
    } finally {
      setBusy(null);
    }
  }

  async function removeRepo() {
    const gone = source;
    setBusy("Removing…");
    setGetError(null);
    try {
      await api.removeLearnSource(gone);
      setSources((list) => list.filter((s) => s.repo !== gone));
      if (checks) {
        keepChecks({ ...checks, previews: checks.previews.filter((p) => !p.source_ref.startsWith(`${gone}@`)) });
      }
      changeSource(repo);
    } catch (err) {
      setGetError(cleanError(err, "Could not remove the repo"));
    } finally {
      setBusy(null);
    }
  }

  // A manual check joins the list (replacing an earlier check of the same release).
  function addCheck(p: LibraryPreview) {
    const base = checks ?? { at: 0, latest: [], previews: [], errors: [] };
    keepChecks({ ...base, previews: [...base.previews.filter((x) => x.source_ref !== p.source_ref), p] });
    setFilters({ ...NO_LIBRARY_FILTERS });
    setSort("status");
  }

  function dropCheck(sourceRef: string) {
    if (!checks) return;
    keepChecks({ ...checks, previews: checks.previews.filter((p) => p.source_ref !== sourceRef) });
  }

  async function check() {
    if (!ref) return;
    setBusy("Checking…");
    setGetError(null);
    try {
      addCheck(await api.checkLearnRelease(ref, source));
    } catch (err) {
      setGetError(cleanError(err, "Could not check"));
    } finally {
      setBusy(null);
    }
  }

  async function onFile(list: FileList | null) {
    const file = list?.[0];
    if (fileInput.current) fileInput.current.value = "";
    if (!file) return;
    setBusy("Reading the zip…");
    setGetError(null);
    try {
      addCheck(await api.uploadLearnZip(file));
    } catch (err) {
      setGetError(cleanError(err, "Could not read the zip"));
    } finally {
      setBusy(null);
    }
  }

  const rows = useMemo(() => buildRows(packs, checks?.previews ?? [], repo, checks?.latest ?? []), [packs, checks, repo]);
  const counts = useMemo(() => showCounts(rows), [rows]);
  const options = useMemo(() => rowOptions(rows), [rows]);
  const shown = useMemo(() => sortRows(filterRows(rows, filters), sort), [rows, filters, sort]);
  const loadable = shown.filter((r) => r.offer && r.offer.kind !== "older"); // going back is one at a time
  const chosenRows = rows.filter((r) => r.offer && chosen.has(r.key));

  // Each chosen pack loads from the check it came from.
  async function loadChosen() {
    if (chosenRows.length === 0) return;
    setBusy("Loading…");
    setGetError(null);
    const groups = new Map<string, { preview: LibraryPreview; keys: string[] }>();
    for (const r of chosenRows) {
      const p = r.offer!.preview;
      const g = groups.get(p.token) ?? { preview: p, keys: [] };
      g.keys.push(r.key);
      groups.set(p.token, g);
    }
    try {
      for (const g of groups.values()) await api.loadLearnPacks(g.preview, g.keys);
      setChosen(new Set());
    } catch (err) {
      const text = cleanError(err, "Could not load");
      setGetError(text.includes("preview is gone") ? `${text} Use "Check for updates" again.` : text);
    } finally {
      await load();
      setBusy(null);
    }
  }

  async function toggle(p: LibraryPack) {
    try {
      await api.setLearnPackActive(p.id, !p.active);
      await load();
    } catch (err) {
      setError(cleanError(err, "Could not change it"));
    }
  }

  function choose(key: string, on: boolean) {
    const next = new Set(chosen);
    if (on) next.add(key);
    else next.delete(key);
    setChosen(next);
  }

  if (!canRead) return <div className="p-6 text-sm text-muted-foreground">The library is for instructors and admins.</div>;

  const manualChecks = (checks?.previews ?? []).filter((p) => !checks?.latest.includes(p.source_ref));

  return (
    <div className="p-6 space-y-6 max-w-6xl">
      <div>
        <h1 className="text-2xl font-semibold">Content library</h1>
        <p className="mt-1 text-sm text-muted-foreground max-w-3xl">
          Learning activities for every class on this server. They come from the{" "}
          <a href={`https://github.com/${repo}`} target="_blank" rel="noreferrer" className="underline">
            {repo || "learn"}
          </a>{" "}
          repo, or from other repos an admin adds. Students find them under Learn and can redo them as often as they like. Hiding a pack keeps
          everyone&apos;s progress.
        </p>
      </div>

      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>}

      {canManage && (
        <section className="rounded-md border p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-semibold">Get packs</h2>
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              {checking ? (
                <span>Checking every repo for new packs and updates…</span>
              ) : checks?.at ? (
                <span>Checked the newest release of every repo {minutesAgo(checks.at)}.</span>
              ) : null}
              <Button variant="outline" size="sm" onClick={() => void checkLatest()} disabled={checking || !!busy}>
                <RefreshCw className={`w-3.5 h-3.5 mr-1 ${checking ? "animate-spin" : ""}`} /> Check for updates
              </Button>
            </div>
          </div>
          {checks?.errors.map((e) => (
            <p key={e.repo} className="text-xs text-comp-signal">
              {e.repo}: {e.detail}
            </p>
          ))}

          <div className="flex flex-wrap items-center gap-2">
            <select
              className="h-9 rounded-md border bg-background px-2 text-sm"
              aria-label="Repo"
              value={adding ? ADD_REPO : source}
              onChange={(e) => pickSource(e.target.value)}
              disabled={!!busy}
            >
              {sources.map((s) => (
                <option key={s.repo} value={s.repo}>
                  {s.repo}
                  {s.default ? " (default)" : ""}
                </option>
              ))}
              <option value={ADD_REPO}>Add a repo…</option>
            </select>
            {!adding && source && source !== repo && (
              <Button variant="ghost" size="sm" onClick={() => void removeRepo()} disabled={!!busy}>
                Remove this repo
              </Button>
            )}
          </div>
          {adding && (
            <div className="flex flex-wrap items-center gap-2">
              <input
                className="h-9 w-80 rounded-md border bg-background px-2 text-sm"
                placeholder="owner/name or https://github.com/owner/name"
                value={newRepo}
                onChange={(e) => setNewRepo(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void addRepo();
                }}
                autoFocus
              />
              <Button onClick={() => void addRepo()} disabled={!newRepo.trim() || !!busy}>
                Add
              </Button>
              <Button variant="ghost" onClick={() => setAdding(false)} disabled={!!busy}>
                Cancel
              </Button>
              <span className="text-xs text-muted-foreground">
                A public GitHub repo laid out like the learn repo. Packs already loaded from another repo stay
                where they are.
              </span>
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="h-9 rounded-md border bg-background px-2 text-sm"
              aria-label="Release or branch"
              value={ref}
              onChange={(e) => setRef(e.target.value)}
              disabled={!releases?.length}
            >
              {releases === null && <option>Looking for releases…</option>}
              {releases?.map((r) => (
                <option key={r.ref} value={r.ref}>
                  {r.label}
                </option>
              ))}
            </select>
            <Button variant="outline" onClick={() => void check()} disabled={!ref || adding || !!busy}>
              Check this release
            </Button>
            <span className="text-sm text-muted-foreground">or</span>
            <Button variant="ghost" onClick={() => fileInput.current?.click()} disabled={!!busy}>
              <Upload className="w-4 h-4 mr-1" /> Upload a release zip
            </Button>
            <input ref={fileInput} type="file" accept=".zip" className="hidden" onChange={(e) => void onFile(e.target.files)} />
            {busy && <span className="text-sm text-muted-foreground">{busy}</span>}
          </div>
          <p className="text-xs text-muted-foreground">
            The newest release of every repo is checked for you. Pick an older release or a test branch here to see
            its packs too. Offline? On a computer with internet, download the release&apos;s zip from GitHub (Releases,
            or Code → Download ZIP), then upload it here.
          </p>
          {manualChecks.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="text-muted-foreground">Also showing packs from</span>
              {manualChecks.map((p) => (
                <span key={p.source_ref} className="inline-flex items-center gap-1 rounded-sm border px-2 py-0.5">
                  {previewLabel(p, repo)}
                  <button
                    type="button"
                    aria-label={`Stop showing ${previewLabel(p, repo)}`}
                    onClick={() => dropCheck(p.source_ref)}
                    className="text-muted-foreground hover:text-foreground"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          )}
          {getError && <p className="text-sm text-destructive">{getError}</p>}
        </section>
      )}

      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="font-semibold">
            Packs{" "}
            <span className="text-sm font-normal text-muted-foreground">
              {counts.loaded} on this server
              {counts.new > 0 && <>, {counts.new} new</>}
              {counts.updates > 0 && (
                <>
                  , <span className="text-comp-signal">{counts.updates} with updates</span>
                </>
              )}
            </span>
          </h2>
          <label className="relative w-full sm:w-72">
            <span className="sr-only">Search packs</span>
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-comp-text-faint" aria-hidden />
            <input
              value={filters.query}
              onChange={(e) => setFilters({ ...filters, query: e.target.value })}
              placeholder="Search names, topics, publishers"
              className="w-full rounded-sm border border-comp-line bg-comp-panel py-2 pl-8 pr-3 text-sm placeholder:text-comp-text-faint focus:border-comp-line-strong focus:outline-none"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
          <Chips
            label="Show"
            value={filters.show}
            options={canManage ? SHOW_LABEL : { all: SHOW_LABEL.all, hidden: SHOW_LABEL.hidden }}
            counts={counts}
            onChange={(v) => setFilters({ ...filters, show: v as LibraryFilters["show"] })}
          />
          {options.types.length > 1 && (
            <Select
              label="Type"
              value={filters.type}
              onChange={(v) => setFilters({ ...filters, type: v })}
              options={{ all: "Any type", ...Object.fromEntries(options.types.map((t) => [t, typeLabel(t)])) }}
            />
          )}
          {options.repos.length > 1 && (
            <Select
              label="Repo"
              value={filters.repo}
              onChange={(v) => setFilters({ ...filters, repo: v })}
              options={{ all: "Any repo", ...Object.fromEntries(options.repos.map((r) => [r, r])) }}
            />
          )}
          <Select label="Sort" value={sort} onChange={(v) => setSort(v as LibrarySort)} options={LIBRARY_SORT_LABEL} />
          {(hasLibraryFilters(filters) || sort !== "status") && (
            <button
              type="button"
              onClick={() => {
                setFilters(NO_LIBRARY_FILTERS);
                setSort("status");
              }}
              className="text-xs text-comp-text-dim underline-offset-2 hover:text-comp-text hover:underline"
            >
              Clear
            </button>
          )}
        </div>

        {canManage && (loadable.length > 0 || chosenRows.length > 0) && (
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => void loadChosen()} disabled={chosenRows.length === 0 || !!busy}>
              Load {chosenRows.length} pack{chosenRows.length === 1 ? "" : "s"}
            </Button>
            {chosenRows.length > 0 && chosenRows.some((r) => !shown.includes(r)) && (
              <span className="text-xs text-muted-foreground">
                {chosenRows.filter((r) => !shown.includes(r)).length} of them hidden by the filters
              </span>
            )}
            {loadable.some((r) => !chosen.has(r.key)) ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setChosen(new Set([...chosen, ...loadable.map((r) => r.key)]))}
                disabled={!!busy}
              >
                Pick all {loadable.length} shown
              </Button>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => setChosen(new Set())} disabled={!!busy}>
                Pick none
              </Button>
            )}
          </div>
        )}

        {loading && <p className="text-sm text-muted-foreground">Loading…</p>}
        {!loading && rows.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No packs loaded yet.{canManage ? (checking ? " Checking for packs…" : " Get some above.") : ""}
          </p>
        )}
        {!loading && rows.length > 0 && shown.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing matches. Try clearing the filters.</p>
        )}
        {shown.length > 0 && (
          <div className="rounded-md border overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-muted/40 text-left">
                <tr>
                  {canManage && <th className="px-3 py-2 w-8" />}
                  <th className="px-3 py-2">Pack</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2 text-right">Items</th>
                  <th className="px-3 py-2 text-right">Students</th>
                  <th className="px-3 py-2">Loaded</th>
                  {canManage && <th className="px-3 py-2" />}
                </tr>
              </thead>
              <tbody>
                {shown.map((r) => (
                  <Row
                    key={r.key}
                    row={r}
                    defaultRepo={repo}
                    canManage={canManage}
                    chosen={chosen.has(r.key)}
                    onChoose={(on) => choose(r.key, on)}
                    onToggle={() => r.loaded && void toggle(r.loaded)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function StatusText({ row }: { row: LibraryRow }) {
  const lines: React.ReactNode[] = [];
  if (hasUpdate(row)) lines.push(<span className="text-comp-signal font-medium">Update to {row.offer!.pack.version}</span>);
  else if (isNewRow(row)) lines.push(<span className="font-medium">New</span>);
  else if (row.loaded) lines.push(<span>Installed</span>);
  if (row.offer?.kind === "older") {
    lines.push(<span className="text-muted-foreground">Can go back to {row.offer.pack.version}</span>);
  }
  if (row.loaded && !row.loaded.active) lines.push(<span className="text-muted-foreground">Hidden from students</span>);
  if (row.broken) lines.push(<span className="text-destructive">Can&apos;t be loaded</span>);
  if ((row.offer?.pack.unknown_refs.length ?? 0) > 0) {
    lines.push(<span className="text-comp-signal">Unknown framework refs</span>);
  }
  return (
    <div className="flex flex-col whitespace-nowrap">
      {lines.map((l, i) => (
        <span key={i}>{l}</span>
      ))}
    </div>
  );
}

function Row({
  row,
  defaultRepo,
  canManage,
  chosen,
  onChoose,
  onToggle,
}: {
  row: LibraryRow;
  defaultRepo: string;
  canManage: boolean;
  chosen: boolean;
  onChoose: (on: boolean) => void;
  onToggle: () => void;
}) {
  const p = row.loaded;
  const offer = row.offer?.pack;
  const broken = row.broken?.pack;
  const publisher = p?.publisher || offer?.publisher;
  return (
    <tr className={`border-t align-top ${p && !p.active ? "opacity-60" : ""}`}>
      {canManage && (
        <td className="px-3 py-2">
          {offer && (
            <input
              type="checkbox"
              aria-label={`Load ${row.title}`}
              checked={chosen}
              onChange={(e) => onChoose(e.target.checked)}
            />
          )}
        </td>
      )}
      <td className="px-3 py-2">
        <span className="font-medium">{row.title}</span>
        <span className="ml-2 text-xs text-muted-foreground">{typeLabel(row.type)}</span>
        {!p && <span className="ml-2 text-xs text-muted-foreground font-comp-mono">{row.key}</span>}
        {p?.summary && <p className="text-xs text-muted-foreground">{p.summary}</p>}
        {(publisher || (p && p.authors.length > 0)) && (
          <p className="text-xs text-muted-foreground">
            {publisher && <>From {publisher}</>}
            {p && p.authors.length > 0 && <>{publisher ? " · " : ""}by {p.authors.join(", ")}</>}
            {p?.license && <> · {licenseLabel(p.license)}</>}
            {p && <> · {LEVEL_LABEL[p.level] ?? p.level}</>}
          </p>
        )}
        {p && p.frameworks.length > 0 && (
          <p className="text-xs text-muted-foreground font-comp-mono">{p.frameworks.join(" ")}</p>
        )}
        {offer && offer.changes.length > 0 && (
          <ul className="mt-1 space-y-0.5 text-xs">
            {offer.changes.map((c) => (
              <li key={c.version}>
                <span className="font-comp-mono">{c.version}</span> <span className="text-muted-foreground">{c.notes}</span>
              </li>
            ))}
          </ul>
        )}
        {offer && offer.unknown_refs.length > 0 && (
          <p className="mt-1 text-xs text-comp-signal">Not in the loaded frameworks: {offer.unknown_refs.join(", ")}</p>
        )}
        {broken && (
          <div className="mt-1 text-xs text-destructive">
            {p ? `Version ${broken.version}` : "This pack"} in {previewLabel(row.broken!.preview, defaultRepo)} can&apos;t be
            loaded:
            <ul className="list-disc pl-4">
              {broken.errors.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </div>
        )}
      </td>
      <td className="px-3 py-2">
        <StatusText row={row} />
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        {p ? p.version : (offer?.version ?? broken?.version ?? "?")}
        {p?.released && <p className="text-xs text-muted-foreground">{releasedOn(p.released)}</p>}
        {!p && (offer?.released ?? broken?.released) && (
          <p className="text-xs text-muted-foreground">{releasedOn((offer?.released ?? broken?.released)!)}</p>
        )}
        <p className="text-xs text-muted-foreground">
          {p ? origin(p, defaultRepo) : row.repo === UPLOADED ? row.offer?.preview.source_ref : refLabelOf(row, defaultRepo)}
        </p>
      </td>
      <td className="px-3 py-2 text-right">{p ? p.items : (offer?.items ?? broken?.items ?? "")}</td>
      <td className="px-3 py-2 text-right">
        {p ? (
          <>
            {p.students}
            <p className="text-xs text-muted-foreground">{p.attempts} tries</p>
          </>
        ) : (
          <span className="text-muted-foreground">–</span>
        )}
      </td>
      <td className="px-3 py-2 whitespace-nowrap">
        {p ? (
          <>
            {when(p.loaded_at)}
            {p.loaded_by && <p className="text-xs text-muted-foreground">{p.loaded_by}</p>}
          </>
        ) : (
          <span className="text-muted-foreground">Not yet</span>
        )}
      </td>
      {canManage && (
        <td className="px-3 py-2 text-right">
          {p && (
            <Button size="sm" variant="outline" onClick={onToggle}>
              {p.active ? "Hide" : "Show"}
            </Button>
          )}
        </td>
      )}
    </tr>
  );
}

function refLabelOf(row: LibraryRow, defaultRepo: string): string {
  const preview = row.offer?.preview ?? row.broken?.preview;
  return preview ? previewLabel(preview, defaultRepo) : "";
}
