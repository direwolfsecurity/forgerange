"use client";

// Paths: ordered steps with a story (for example the company ladder). Each
// step points at Learn packs and Practice labs; a teacher signs steps off.
// Teachers who can change content also load paths here, from the learn
// repo (a release or branch) or from a zip.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Route, Upload } from "lucide-react";

import { api } from "@/lib/api";
import type { LearnRelease } from "@/lib/api/learn";
import type { PathLoadResult, PathSummary } from "@/lib/api/paths";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { Button } from "@/components/ui/button";

function canLoad(capabilities: string[]): boolean {
  return (
    capabilities.includes("*") || capabilities.includes("platform:admin") || capabilities.includes("content:write")
  );
}

function PathCard({ path }: { path: PathSummary }) {
  const pct = path.steps ? Math.round((path.passed / path.steps) * 100) : 0;
  return (
    <Link href={`/paths/${path.id}`} className="block">
      <Panel className="h-full transition-colors hover:border-comp-line-strong">
        <PanelBody className="flex h-full flex-col gap-3 p-4">
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-lg font-semibold">{path.title}</h2>
            {!path.active && (
              <span className="font-comp-mono text-xs uppercase text-comp-text-faint">Hidden</span>
            )}
          </div>
          <p className="flex-1 text-sm text-comp-text-dim">{path.summary}</p>
          <div className="flex items-center gap-3 text-xs text-comp-text-dim">
            <span>{path.steps} steps</span>
            <span>{path.unit === "team" ? "Team path" : "On your own"}</span>
            <span>v{path.version}</span>
          </div>
          <div className="h-1.5 rounded-sm bg-comp-panel-alt" aria-label={`${path.passed} of ${path.steps} passed`}>
            <div className="h-full rounded-sm bg-comp-telemetry" style={{ width: `${pct}%` }} />
          </div>
          <p className="text-xs text-comp-text-dim">
            {path.passed} of {path.steps} passed
          </p>
        </PanelBody>
      </Panel>
    </Link>
  );
}

function Loader({ onLoaded }: { onLoaded: () => void }) {
  const [releases, setReleases] = useState<LearnRelease[]>([]);
  const [ref, setRef] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PathLoadResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listLearnReleases()
      .then((list) => {
        setReleases(list);
        if (list.length) setRef(list[0].ref);
      })
      .catch(() => setReleases([]));
  }, []);

  const run = async (job: () => Promise<PathLoadResult>) => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await job());
      onLoaded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load paths");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel>
      <PanelBody className="flex flex-col gap-3 p-4">
        <SectionHead label="Load paths" />
        <p className="text-sm text-comp-text-dim">
          Paths come from the learn repo, the same place as Learn packs. Load the Learn packs and Practice labs too,
          or a path shows those steps as &quot;not on this server&quot;.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="rounded-sm border border-comp-line bg-comp-panel-alt px-2 py-1.5 text-sm"
            value={ref}
            onChange={(e) => setRef(e.target.value)}
            aria-label="Release or branch"
          >
            {releases.length === 0 && <option value="main">main</option>}
            {releases.map((r) => (
              <option key={r.ref} value={r.ref}>
                {r.label}
              </option>
            ))}
          </select>
          <Button disabled={busy} onClick={() => run(() => api.loadPaths(ref || "main"))}>
            {busy ? "Loading…" : "Load from the learn repo"}
          </Button>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-sm border border-comp-line px-3 py-1.5 text-sm">
            <Upload className="h-4 w-4" />
            Upload a zip
            <input
              type="file"
              accept=".zip"
              className="hidden"
              disabled={busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void run(() => api.uploadPathsZip(file));
              }}
            />
          </label>
        </div>
        {error && <p className="text-sm text-comp-signal">{error}</p>}
        {result && (
          <div className="text-sm">
            <p>
              Loaded {result.loaded.length} path{result.loaded.length === 1 ? "" : "s"} from {result.source_ref}.
            </p>
            {result.problems.map((p) => (
              <div key={p.key} className="mt-2">
                <p className="text-comp-signal">{p.key} was not loaded:</p>
                <ul className="list-disc pl-6 text-comp-text-dim">
                  {p.errors.map((e) => (
                    <li key={e}>{e}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}

export default function PathsPage() {
  const { capabilities } = useAppShell();
  const [paths, setPaths] = useState<PathSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    api
      .listPaths()
      .then(setPaths)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load paths"));
  }, []);

  useEffect(refresh, [refresh]);

  return (
    <div className="flex flex-col gap-6 p-6">
      <div className="flex items-center gap-3">
        <Route className="h-6 w-6 text-comp-text-dim" />
        <h1 className="text-2xl font-semibold">Paths</h1>
      </div>
      <p className="max-w-3xl text-comp-text-dim">
        A path is a story told in steps. Each step has things to learn, labs to try, and something to build. Your
        teacher signs a step off when you show it working.
      </p>
      {error && <p className="text-comp-signal">{error}</p>}
      {paths === null && !error && <p className="text-sm text-comp-text-dim">Loading…</p>}
      {paths !== null && paths.length === 0 && <p className="text-comp-text-dim">No paths yet.</p>}
      {paths !== null && paths.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {paths.map((p) => (
            <PathCard key={p.id} path={p} />
          ))}
        </div>
      )}
      {canLoad(capabilities) && <Loader onLoaded={refresh} />}
    </div>
  );
}
