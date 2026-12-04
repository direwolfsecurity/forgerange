"use client";

// Frameworks: the MITRE catalogs ForgeRange knows (ATT&CK, D3FEND, CAR,
// Engage, ATLAS, CAPEC, CWE). An admin checks for a new release (or uploads
// the files when the server is offline), sees what would change, then
// applies it. Items are never deleted. Instructors can browse.
// Admins can also add their own framework (a state task list, say) and
// load it from a CSV; packs map to it as <key>:<id>, like cte:502.

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import { kindLabel, type FrameworkCatalog, type FrameworkSync } from "@/lib/api/frameworkCatalogs";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Plus, RefreshCw, Trash2, Upload } from "lucide-react";

import { CheckSummary } from "./_components/CheckSummary";
import { CatalogBrowser } from "./_components/CatalogBrowser";

function when(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
}

function cleanError(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

export default function FrameworksPage() {
  const { capabilities } = useAppShell();
  const canRead = capabilities.includes("*") || capabilities.includes("content:read");

  const [catalogs, setCatalogs] = useState<FrameworkCatalog[]>([]);
  const [canSync, setCanSync] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<Record<string, string>>({});
  const [rowError, setRowError] = useState<Record<string, string>>({});
  const [adding, setAdding] = useState(false);
  const [newKey, setNewKey] = useState("");
  const [newName, setNewName] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [addError, setAddError] = useState<string | null>(null);
  const uploadFor = useRef<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const out = await api.listFrameworkCatalogs();
      setCatalogs(out.catalogs);
      setCanSync(out.can_sync);
      setError(null);
    } catch (err) {
      setError(cleanError(err, "Could not load the frameworks"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (canRead) void load();
    else setLoading(false);
  }, [canRead, load]);

  async function run(key: string, label: string, work: () => Promise<FrameworkSync>) {
    setBusy((b) => ({ ...b, [key]: label }));
    setRowError((e) => ({ ...e, [key]: "" }));
    try {
      await work();
    } catch (err) {
      setRowError((e) => ({ ...e, [key]: cleanError(err, "That did not work") }));
    } finally {
      setBusy((b) => {
        const next = { ...b };
        delete next[key];
        return next;
      });
      await load();
    }
  }

  const check = (key: string) => run(key, "Checking…", () => api.checkFrameworkOnline(key));
  const apply = (key: string, syncId: string) => run(key, "Loading…", () => api.applyFrameworkSync(syncId));

  async function checkAll() {
    for (const c of catalogs) {
      if (!c.custom) await check(c.key);
    }
  }

  async function addCustom() {
    setAddError(null);
    try {
      const made = await api.addCustomFramework({
        key: newKey.trim().toLowerCase(),
        name: newName.trim(),
        description: newDescription.trim() || undefined,
      });
      setAdding(false);
      setNewKey("");
      setNewName("");
      setNewDescription("");
      await load();
      pickFiles(made.key);
    } catch (err) {
      setAddError(cleanError(err, "Could not add it"));
    }
  }

  async function removeCustom(c: FrameworkCatalog) {
    const sure = window.confirm(
      `Remove ${c.name} and its ${c.items} items? Packs that map to ${c.key}: keep their IDs and show them as unknown until you load it again.`,
    );
    if (!sure) return;
    setRowError((e) => ({ ...e, [c.key]: "" }));
    try {
      await api.deleteCustomFramework(c.key);
    } catch (err) {
      setRowError((e) => ({ ...e, [c.key]: cleanError(err, "Could not remove it") }));
    }
    await load();
  }

  function pickFiles(key: string) {
    uploadFor.current = key;
    fileInput.current?.click();
  }

  function onFiles(list: FileList | null) {
    const key = uploadFor.current;
    if (!key || !list || list.length === 0) return;
    const files = Array.from(list);
    if (fileInput.current) fileInput.current.value = "";
    void run(key, "Reading files…", () => api.checkFrameworkUpload(key, files));
  }

  if (!canRead) {
    return <div className="p-6 text-sm text-muted-foreground">Frameworks are for instructors and admins.</div>;
  }

  const anyBusy = Object.keys(busy).length > 0;

  return (
    <div className="p-6 space-y-6 max-w-6xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Frameworks</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-3xl">
            The catalogs that learning content and labs map to: MITRE&apos;s, and any of your own. Check for update fetches the newest
            release from MITRE and shows what would change; nothing changes until you load it. No internet?
            Download the files on another computer and use Upload files. Items are never deleted: one MITRE
            retires stays here, marked, so content mapped to it keeps working.
          </p>
        </div>
        {canSync && (
          <Button variant="outline" onClick={() => void checkAll()} disabled={anyBusy || loading}>
            <RefreshCw className={`w-4 h-4 mr-1 ${anyBusy ? "animate-spin" : ""}`} />
            Check all
          </Button>
        )}
      </div>

      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>}
      {loading && <p className="text-sm text-muted-foreground">Loading…</p>}

      <input
        ref={fileInput}
        type="file"
        multiple
        accept=".json,.yaml,.yml,.xml,.zip,.jsonld,.csv"
        className="hidden"
        onChange={(e) => onFiles(e.target.files)}
      />

      <div className="space-y-3">
        {catalogs.map((c) => (
          <div key={c.key} className="rounded-md border p-4 space-y-3">
            <div className="flex flex-col sm:flex-row items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <h2 className="font-semibold">
                  {c.name}{" "}
                  <span className="ml-1 text-xs font-normal text-muted-foreground font-comp-mono">{c.key}:</span>
                </h2>
                {c.description && <p className="text-sm text-muted-foreground">{c.description}</p>}
                <p className="mt-1 text-sm">
                  {c.version ? (
                    <>
                      Loaded: <span className="font-medium">{c.version}</span>, {c.items.toLocaleString()} items
                      <span className="text-muted-foreground"> · {when(c.last_applied_at)}</span>
                    </>
                  ) : (
                    <span className="text-muted-foreground">Not loaded yet.</span>
                  )}
                </p>
                {c.items > 0 && (
                  <p className="text-xs text-muted-foreground">
                    {Object.entries(c.kinds)
                      .map(([k, n]) => `${n.toLocaleString()} ${kindLabel(k, n).toLowerCase()}`)
                      .join(" · ")}
                  </p>
                )}
              </div>
              {canSync && (
                <div className="flex gap-2 shrink-0">
                  {!c.custom && (
                    <Button size="sm" variant="outline" onClick={() => void check(c.key)} disabled={!!busy[c.key]}>
                      <RefreshCw className={`w-4 h-4 mr-1 ${busy[c.key] ? "animate-spin" : ""}`} />
                      {busy[c.key] ?? "Check for update"}
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant={c.custom ? "outline" : "ghost"}
                    onClick={() => pickFiles(c.key)}
                    disabled={!!busy[c.key]}
                    title={`Upload ${c.upload_hint}`}
                  >
                    <Upload className="w-4 h-4 mr-1" /> {c.custom ? (busy[c.key] ?? "Upload CSV") : "Upload files"}
                  </Button>
                  {c.custom && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => void removeCustom(c)}
                      disabled={!!busy[c.key]}
                      title="Remove this framework"
                      aria-label={`Remove ${c.name}`}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  )}
                </div>
              )}
            </div>

            {rowError[c.key] && <p className="text-sm text-destructive">{rowError[c.key]}</p>}
            {!rowError[c.key] && c.last_failed && (
              <p className="text-sm text-destructive">
                Last check failed ({when(c.last_failed.created_at)}): {c.last_failed.error}
              </p>
            )}
            {canSync &&
              (c.custom ? (
                <p className="text-xs text-muted-foreground">
                  Your own framework. Upload {c.upload_hint}. Uploading again updates it. Packs map to it as{" "}
                  <span className="font-comp-mono">{c.key}:ID</span>.
                </p>
              ) : (
                <p className="text-xs text-muted-foreground">
                  From <span className="font-comp-mono break-all">{c.where}</span>. Offline: upload {c.upload_hint}.
                </p>
              ))}

            {c.pending && (
              <CheckSummary
                sync={c.pending}
                canApply={canSync}
                busy={!!busy[c.key]}
                onApply={() => void apply(c.key, c.pending!.id)}
              />
            )}
          </div>
        ))}
      </div>

      {canSync && (
        <div className="rounded-md border border-dashed p-4 space-y-3">
          {!adding ? (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="font-semibold">Your own framework</h2>
                <p className="text-sm text-muted-foreground max-w-3xl">
                  A state task list, a course outline or certification objectives. Add it here, then upload a CSV
                  with the columns <span className="font-comp-mono">id</span> and{" "}
                  <span className="font-comp-mono">name</span> (and, if you like,{" "}
                  <span className="font-comp-mono">kind</span>, <span className="font-comp-mono">parent</span>,{" "}
                  <span className="font-comp-mono">description</span>, <span className="font-comp-mono">url</span>).
                  Learning packs map to it the same way as to ATT&amp;CK.
                </p>
              </div>
              <Button size="sm" variant="outline" onClick={() => setAdding(true)}>
                <Plus className="w-4 h-4 mr-1" /> Add a framework
              </Button>
            </div>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                void addCustom();
              }}
            >
              <h2 className="font-semibold">Add your own framework</h2>
              <div className="grid gap-3 sm:grid-cols-[10rem_1fr]">
                <label className="text-sm space-y-1">
                  <span>Key</span>
                  <Input value={newKey} onChange={(e) => setNewKey(e.target.value)} placeholder="cte" maxLength={16} required />
                </label>
                <label className="text-sm space-y-1">
                  <span>Name</span>
                  <Input
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    placeholder="Networking task list (CIP 11.0901)"
                    maxLength={120}
                    required
                  />
                </label>
              </div>
              <label className="text-sm space-y-1 block">
                <span>Description (optional)</span>
                <Input value={newDescription} onChange={(e) => setNewDescription(e.target.value)} maxLength={1000} />
              </label>
              <p className="text-xs text-muted-foreground">
                The key is the prefix packs use: key <span className="font-comp-mono">cte</span> and task 502 make{" "}
                <span className="font-comp-mono">cte:502</span>. Lowercase letters and digits. It can&apos;t be changed later.
              </p>
              {addError && <p className="text-sm text-destructive">{addError}</p>}
              <div className="flex gap-2">
                <Button size="sm" type="submit" disabled={!newKey.trim() || !newName.trim()}>
                  Add, then upload the CSV
                </Button>
                <Button size="sm" type="button" variant="ghost" onClick={() => setAdding(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}
        </div>
      )}

      {catalogs.some((c) => c.items > 0) && <CatalogBrowser catalogs={catalogs.filter((c) => c.items > 0)} />}
    </div>
  );
}
