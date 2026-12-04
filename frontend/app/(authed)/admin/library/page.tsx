"use client";

// Content library: the learning packs on this server, for every class.
// Get packs from a release or branch of a learn repo on GitHub (Dire
// Wolf's, or one an admin added), or upload the release zip when the
// server is offline. Hiding a pack keeps everyone's
// progress; showing it again brings it back.

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { licenseLabel, releasedOn } from "@/components/learn/PackCredits";
import { LEVEL_LABEL, TYPE_LABEL, type LearnRelease, type LearnSource, type LibraryPack, type LibraryPreview, type PreviewPack } from "@/lib/api/learn";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Button } from "@/components/ui/button";
import { Download, Upload } from "lucide-react";

const STATUS_TEXT: Record<PreviewPack["status"], string> = {
  new: "New",
  update: "Update",
  same: "Already loaded",
  older: "Older than loaded",
  invalid: "Has problems",
  elsewhere: "From another repo",
};

const ADD_REPO = "__add__";

// Where a loaded pack came from: "v1.2.0" for the default repo,
// "teacherb/learn: add-http-packs" for an added one.
function origin(p: LibraryPack, defaultRepo: string): string {
  if (p.source !== "github") return p.source_ref;
  const at = p.source_ref.indexOf("@");
  const from = at === -1 ? defaultRepo : p.source_ref.slice(0, at);
  const ref = (at === -1 ? p.source_ref : p.source_ref.slice(at + 1)).replace(/^(tags|heads)\//, "");
  return from === defaultRepo ? ref : `${from}: ${ref}`;
}

function cleanError(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

function when(iso: string): string {
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", year: "numeric" });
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
  const [preview, setPreview] = useState<LibraryPreview | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState<string | null>(null);
  const [getError, setGetError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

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
    setPreview(null);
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
      setPreview(null);
      changeSource(repo);
    } catch (err) {
      setGetError(cleanError(err, "Could not remove the repo"));
    } finally {
      setBusy(null);
    }
  }

  function showPreview(p: LibraryPreview) {
    setPreview(p);
    setChosen(new Set(p.packs.filter((x) => x.status === "new" || x.status === "update").map((x) => x.key)));
  }

  async function check() {
    if (!ref) return;
    setBusy("Checking…");
    setGetError(null);
    try {
      showPreview(await api.checkLearnRelease(ref, source));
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
      showPreview(await api.uploadLearnZip(file));
    } catch (err) {
      setGetError(cleanError(err, "Could not read the zip"));
    } finally {
      setBusy(null);
    }
  }

  async function loadChosen() {
    if (!preview || chosen.size === 0) return;
    setBusy("Loading…");
    setGetError(null);
    try {
      await api.loadLearnPacks(preview, [...chosen]);
      setPreview(null);
      await load();
    } catch (err) {
      setGetError(cleanError(err, "Could not load"));
    } finally {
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

  if (!canRead) return <div className="p-6 text-sm text-muted-foreground">The library is for instructors and admins.</div>;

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
          <h2 className="font-semibold">Get packs</h2>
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
              <Download className="w-4 h-4 mr-1" /> Check this release
            </Button>
            <span className="text-sm text-muted-foreground">or</span>
            <Button variant="ghost" onClick={() => fileInput.current?.click()} disabled={!!busy}>
              <Upload className="w-4 h-4 mr-1" /> Upload a release zip
            </Button>
            <input ref={fileInput} type="file" accept=".zip" className="hidden" onChange={(e) => void onFile(e.target.files)} />
            {busy && <span className="text-sm text-muted-foreground">{busy}</span>}
          </div>
          <p className="text-xs text-muted-foreground">
            Offline? On a computer with internet, download the release&apos;s zip from GitHub (Releases, or Code →
            Download ZIP), then upload it here.
          </p>
          {getError && <p className="text-sm text-destructive">{getError}</p>}

          {preview && (
            <div className="space-y-2">
              <p className="text-sm">
                <span className="font-medium">{preview.source_ref}</span>: {preview.packs.length} pack
                {preview.packs.length === 1 ? "" : "s"}.
              </p>
              {preview.packs.length === 0 ? (
                <p className="text-sm text-muted-foreground">This release has no packs yet.</p>
              ) : (
                <div className="rounded-md border overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/40 text-left">
                      <tr>
                        <th className="px-3 py-2 w-8" />
                        <th className="px-3 py-2">Pack</th>
                        <th className="px-3 py-2">Version</th>
                        <th className="px-3 py-2 text-right">Items</th>
                        <th className="px-3 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.packs.map((p) => (
                        <tr key={p.key} className="border-t align-top">
                          <td className="px-3 py-2">
                            <input
                              type="checkbox"
                              disabled={p.status === "invalid" || p.status === "elsewhere"}
                              checked={chosen.has(p.key)}
                              onChange={(e) => {
                                const next = new Set(chosen);
                                if (e.target.checked) next.add(p.key);
                                else next.delete(p.key);
                                setChosen(next);
                              }}
                            />
                          </td>
                          <td className="px-3 py-2">
                            <span className="font-medium">{p.title}</span>{" "}
                            <span className="text-xs text-muted-foreground font-comp-mono">{p.key}</span>
                            {p.type && <span className="ml-1 text-xs text-muted-foreground">({TYPE_LABEL[p.type] ?? p.type})</span>}
                            {p.publisher && (
                              <p className="text-xs text-muted-foreground">
                                From {p.publisher}
                                {p.released && <>, released {releasedOn(p.released)}</>}
                              </p>
                            )}
                            {p.changes.length > 0 && (p.status === "new" || p.status === "update") && (
                              <ul className="mt-1 space-y-0.5 text-xs">
                                {p.changes.map((c) => (
                                  <li key={c.version}>
                                    <span className="font-comp-mono">{c.version}</span>{" "}
                                    <span className="text-muted-foreground">{c.notes}</span>
                                  </li>
                                ))}
                              </ul>
                            )}
                            {p.errors.length > 0 && (
                              <ul className="mt-1 text-xs text-destructive list-disc pl-4">
                                {p.errors.map((e) => (
                                  <li key={e}>{e}</li>
                                ))}
                              </ul>
                            )}
                            {p.unknown_refs.length > 0 && (
                              <p className="mt-1 text-xs text-comp-signal">
                                Not in the loaded frameworks: {p.unknown_refs.join(", ")}
                              </p>
                            )}
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            {p.version ?? "?"}
                            {p.loaded_version && p.loaded_version !== p.version && (
                              <span className="text-xs text-muted-foreground"> (loaded {p.loaded_version})</span>
                            )}
                          </td>
                          <td className="px-3 py-2 text-right">{p.items}</td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            {STATUS_TEXT[p.status]}
                            {p.status === "elsewhere" && p.loaded_from && (
                              <p className="text-xs text-muted-foreground">Loaded from {p.loaded_from}</p>
                            )}
                            {p.loaded_active === false && <span className="text-xs text-muted-foreground"> (hidden)</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="flex gap-2">
                <Button onClick={() => void loadChosen()} disabled={chosen.size === 0 || !!busy}>
                  Load {chosen.size} pack{chosen.size === 1 ? "" : "s"}
                </Button>
                <Button variant="ghost" onClick={() => setPreview(null)} disabled={!!busy}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </section>
      )}

      <section className="space-y-2">
        <h2 className="font-semibold">On this server ({packs.length})</h2>
        {loading && <p className="text-sm text-muted-foreground">Loading…</p>}
        {!loading && packs.length === 0 && (
          <p className="text-sm text-muted-foreground">No packs loaded yet.{canManage ? " Get some above." : ""}</p>
        )}
        {packs.length > 0 && (
          <div className="rounded-md border overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-muted/40 text-left">
                <tr>
                  <th className="px-3 py-2">Pack</th>
                  <th className="px-3 py-2">Level</th>
                  <th className="px-3 py-2 text-right">Items</th>
                  <th className="px-3 py-2">Version</th>
                  <th className="px-3 py-2 text-right">Students</th>
                  <th className="px-3 py-2">Loaded</th>
                  {canManage && <th className="px-3 py-2" />}
                </tr>
              </thead>
              <tbody>
                {packs.map((p) => (
                  <tr key={p.id} className={`border-t align-top ${p.active ? "" : "opacity-60"}`}>
                    <td className="px-3 py-2">
                      <span className="font-medium">{p.title}</span>
                      <span className="ml-2 text-xs text-muted-foreground">{TYPE_LABEL[p.type] ?? p.type}</span>
                      {!p.active && <span className="ml-2 text-xs text-muted-foreground">hidden from students</span>}
                      <p className="text-xs text-muted-foreground">{p.summary}</p>
                      {(p.publisher || p.authors.length > 0) && (
                        <p className="text-xs text-muted-foreground">
                          {p.publisher && <>From {p.publisher}</>}
                          {p.authors.length > 0 && <>{p.publisher ? " · " : ""}by {p.authors.join(", ")}</>}
                          {p.license && <> · {licenseLabel(p.license)}</>}
                        </p>
                      )}
                      {p.frameworks.length > 0 && (
                        <p className="text-xs text-muted-foreground font-comp-mono">{p.frameworks.join(" ")}</p>
                      )}
                    </td>
                    <td className="px-3 py-2">{LEVEL_LABEL[p.level] ?? p.level}</td>
                    <td className="px-3 py-2 text-right">{p.items}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {p.version}
                      {p.released && <p className="text-xs text-muted-foreground">{releasedOn(p.released)}</p>}
                      <p className="text-xs text-muted-foreground">{origin(p, repo)}</p>
                    </td>
                    <td className="px-3 py-2 text-right">
                      {p.students}
                      <p className="text-xs text-muted-foreground">{p.attempts} tries</p>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {when(p.loaded_at)}
                      {p.loaded_by && <p className="text-xs text-muted-foreground">{p.loaded_by}</p>}
                    </td>
                    {canManage && (
                      <td className="px-3 py-2 text-right">
                        <Button size="sm" variant="outline" onClick={() => void toggle(p)}>
                          {p.active ? "Hide" : "Show"}
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
