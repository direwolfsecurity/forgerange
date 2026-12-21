"use client";

// Range > Logs: one list, newest first, of
//   Lab      every practice lab run and how it ended (the real reason a lab
//            failed; students only see "The lab could not start")
//   Session  the range session timeline
//   Admin    what admins did from ForgeRange (stop, extend, setup, servers)
// Filters for time, kind, server, handle and failed only; CSV download.
// The same failure repeated back to back collapses into one line.
// (app/routes/operations.py get_log)

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { Download, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import type { LogKind, LogLine, LogQuery } from "@/lib/api/operations";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ProvisioningLog } from "../proxmox/_components/ProvisioningLog";
import { SolveProfileCard } from "@/components/practice/SolveProfileCard";

const HOURS = [
  { value: 1, label: "Last hour" },
  { value: 12, label: "Last 12 hours" },
  { value: 24, label: "Last 24 hours" },
  { value: 24 * 7, label: "Last 7 days" },
  { value: 24 * 30, label: "Last 30 days" },
];

const KIND_LABEL: Record<LogKind, string> = { lab: "Lab", session: "Session", admin: "Admin" };
const GROUP_AT = 3; // this many of the same failure in a row become one line

type Row = { kind: "line"; line: LogLine } | { kind: "group"; key: string; lines: LogLine[] };

function when(iso: string, long: boolean): string {
  const d = new Date(iso);
  return long
    ? d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })
    : d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

/** Failures with the same kind and reason, one after the other, become one group. */
function groupRows(lines: LogLine[]): Row[] {
  const rows: Row[] = [];
  let run: LogLine[] = [];
  const flush = () => {
    if (run.length >= GROUP_AT) rows.push({ kind: "group", key: run[0].id, lines: run });
    else run.forEach((line) => rows.push({ kind: "line", line }));
    run = [];
  };
  for (const line of lines) {
    const same = run.length > 0 && !line.ok && run[0].kind === line.kind && run[0].detail === line.detail;
    if (same) {
      run.push(line);
      continue;
    }
    flush();
    if (!line.ok) run = [line];
    else rows.push({ kind: "line", line });
  }
  flush();
  return rows;
}

function uniq(values: (string | null)[]): string[] {
  return [...new Set(values.filter((v): v is string => !!v))].sort();
}

export default function LogsPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [query, setQuery] = useState<LogQuery>({ hours: 24, kind: "", server: "", handle: "", failed: false });
  const [handleText, setHandleText] = useState("");
  const [lines, setLines] = useState<LogLine[] | null>(null);
  const [servers, setServers] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [showRecords, setShowRecords] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.getLog(query);
      setLines(res.lines);
      setServers((old) => uniq([...old, ...res.lines.map((l) => l.server)]));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read the log");
    }
  }, [query]);

  useEffect(() => {
    if (allowed) void load();
  }, [allowed, load]);

  // Typing a handle filters after a short pause, not on every key.
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery((q) => ({ ...q, handle: handleText.trim() })), 400);
    return () => window.clearTimeout(timer);
  }, [handleText]);

  const rows = useMemo(() => groupRows(lines ?? []), [lines]);
  const long = query.hours > 24;

  if (!allowed) {
    return <div className="p-6 text-muted-foreground">Only platform admins can see this page.</div>;
  }

  const failed = (lines ?? []).filter((l) => !l.ok).length;

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Logs</h1>
          <p className="text-sm text-muted-foreground">
            Lab runs, range sessions and what admins did, newest first. Students only see &ldquo;The lab could not
            start&rdquo;; the reason is here.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-4 h-4 mr-1" /> Refresh
          </Button>
          <Button variant="outline" size="sm" asChild>
            <a href={api.logCsvUrl(query)}>
              <Download className="w-4 h-4 mr-1" /> CSV
            </a>
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="space-y-1">
          <span className="block text-xs text-muted-foreground">When</span>
          <select
            className="h-9 rounded-md border bg-background px-2"
            value={query.hours}
            onChange={(e) => setQuery((q) => ({ ...q, hours: Number(e.target.value) }))}
          >
            {HOURS.map((h) => (
              <option key={h.value} value={h.value}>
                {h.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted-foreground">Kind</span>
          <select
            className="h-9 rounded-md border bg-background px-2"
            value={query.kind}
            onChange={(e) => setQuery((q) => ({ ...q, kind: e.target.value as LogKind | "" }))}
          >
            <option value="">Everything</option>
            <option value="lab">Labs</option>
            <option value="session">Range sessions</option>
            <option value="admin">Admin actions</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted-foreground">Server</span>
          <select
            className="h-9 rounded-md border bg-background px-2"
            value={query.server}
            onChange={(e) => setQuery((q) => ({ ...q, server: e.target.value }))}
          >
            <option value="">All servers</option>
            {servers.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted-foreground">Handle</span>
          <input
            className="h-9 w-40 rounded-md border bg-background px-2"
            placeholder="any"
            value={handleText}
            onChange={(e) => setHandleText(e.target.value)}
          />
        </label>
        <label className="flex h-9 items-center gap-2">
          <input
            type="checkbox"
            checked={!!query.failed}
            onChange={(e) => setQuery((q) => ({ ...q, failed: e.target.checked }))}
          />
          Failed only
        </label>
        {lines && (
          <span className="h-9 flex items-center text-muted-foreground">
            {lines.length} line{lines.length === 1 ? "" : "s"}
            {failed ? `, ${failed} failed` : ""}
          </span>
        )}
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-left">
            <tr>
              <th className="px-3 py-2">When</th>
              <th className="px-3 py-2">Kind</th>
              <th className="px-3 py-2">What</th>
              <th className="px-3 py-2">Who</th>
              <th className="px-3 py-2">Server</th>
              <th className="px-3 py-2">Result</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              if (row.kind === "line") return <LineRow key={row.line.id} line={row.line} long={long} />;
              const first = row.lines[row.lines.length - 1];
              const last = row.lines[0];
              const isOpen = open.has(row.key);
              return (
                <Fragment key={row.key}>
                  <tr className="border-t align-top bg-destructive/5">
                    <td className="px-3 py-2 whitespace-nowrap">
                      {when(first.at, long)}–{when(last.at, false)}
                    </td>
                    <td className="px-3 py-2">{KIND_LABEL[last.kind]}</td>
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        className="font-medium text-destructive hover:underline"
                        aria-expanded={isOpen}
                        onClick={() =>
                          setOpen((s) => {
                            const next = new Set(s);
                            if (next.has(row.key)) next.delete(row.key);
                            else next.add(row.key);
                            return next;
                          })
                        }
                      >
                        {isOpen ? "▾" : "▸"} {row.lines.length} failed the same way
                      </button>
                      <div className="text-xs text-muted-foreground">{uniq(row.lines.map((l) => l.what)).join(", ")}</div>
                    </td>
                    <td className="px-3 py-2">{uniq(row.lines.map((l) => l.handle)).join(", ")}</td>
                    <td className="px-3 py-2">{uniq(row.lines.map((l) => l.server)).join(", ") || "—"}</td>
                    <td className="px-3 py-2 font-mono text-xs break-all text-destructive">{last.detail}</td>
                  </tr>
                  {isOpen && row.lines.map((line) => <LineRow key={line.id} line={line} long={long} inner />)}
                </Fragment>
              );
            })}
            {lines !== null && lines.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-4 text-center text-muted-foreground">
                  Nothing in this time.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <section className="space-y-2">
        <button
          type="button"
          className="text-lg font-semibold hover:underline"
          aria-expanded={showRecords}
          onClick={() => setShowRecords((v) => !v)}
        >
          {showRecords ? "▾" : "▸"} Range session machine records
        </button>
        <p className="text-sm text-muted-foreground">
          The machines ForgeRange recorded for range sessions, with clean-up of records that no longer exist.
        </p>
        {showRecords && <ProvisioningLog />}
      </section>
    </div>
  );
}

function LineRow({ line, long, inner }: { line: LogLine; long: boolean; inner?: boolean }) {
  const [sensor, setSensor] = useState(false);
  const seen = line.kind === "lab" && line.run_id && line.profile?.state === "done";
  return (
    <>
      <tr className={cn("border-t align-top", inner && "bg-muted/20")}>
        <td className={cn("px-3 py-2 whitespace-nowrap", inner && "pl-6")}>{when(line.at, long)}</td>
        <td className="px-3 py-2">{KIND_LABEL[line.kind]}</td>
        <td className="px-3 py-2">{line.what}</td>
        <td className="px-3 py-2">{line.handle ?? "—"}</td>
        <td className="px-3 py-2 whitespace-nowrap">
          {line.server ?? "—"}
          {line.where && <span className="text-muted-foreground"> · {line.where}</span>}
        </td>
        <td className={cn("px-3 py-2", line.ok ? "" : "font-mono text-xs break-all text-destructive")}>
          {line.detail}
          {seen && (
            <button
              type="button"
              aria-expanded={sensor}
              onClick={() => setSensor(!sensor)}
              className="ml-2 text-xs underline underline-offset-2"
            >
              {sensor ? "Hide sensor" : "Sensor"}
            </button>
          )}
        </td>
      </tr>
      {seen && sensor && (
        <tr className="bg-muted/10">
          <td colSpan={6} className="px-6 py-3">
            <SolveProfileCard runId={line.run_id as string} fileName={`${line.handle ?? "run"}-${line.at.slice(0, 16).replace(/[-:T]/g, "")}.pcap`} teacher />
          </td>
        </tr>
      )}
    </>
  );
}
