"use client";

// Admin > Range > Ansible: make changes on the range network gear with
// rangeplay (Ansible) on the backup server, from ForgeRange. The same three
// things as `sudo rangeplay`: run a playbook, add config lines, or one
// "show" command. A dry run first, always: it shows what would change and
// changes nothing. "Do it" is a second, deliberate click.
//
// The devices and teams come from the Range inventory (ForgeRange sends them
// to the backup server). Logins never leave the backup server.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { AnsibleRun, AnsibleState, RunAction, RunRequest } from "@/lib/api/rangeAssets";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ArrowLeft, Play, RefreshCw } from "lucide-react";

const SELECT_CLASS = "h-9 rounded-md border border-input bg-background px-2 text-sm";

const ACTION_WORDS: Record<RunAction, string> = {
  run: "Run a playbook",
  lines: "Add config lines",
  show: "One show command",
};

function when(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function describe(r: AnsibleRun): string {
  const what =
    r.action === "show" ? r.command : r.action === "lines" ? `${r.lines?.length ?? 0} config line(s)` : r.playbook;
  const mode = r.action === "show" ? "show" : r.go ? "CHANGE" : "dry run";
  return `${mode}: ${what ?? "?"} on ${r.limit ?? "?"}`;
}

export default function AnsiblePage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [state, setState] = useState<AnsibleState | null>(null);
  const [runs, setRuns] = useState<AnsibleRun[]>([]);
  const [queued, setQueued] = useState<AnsibleRun[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [action, setAction] = useState<RunAction>("run");
  const [playbook, setPlaybook] = useState("");
  const [limit, setLimit] = useState("");
  const [vars, setVars] = useState("");
  const [lines, setLines] = useState("");
  const [parents, setParents] = useState("");
  const [command, setCommand] = useState("show ip interface brief");
  const [starting, setStarting] = useState(false);

  // The run being followed, and its output so far.
  const [current, setCurrent] = useState<AnsibleRun | null>(null);
  const [output, setOutput] = useState("");
  const offset = useRef(0);
  // The dry run the "Do it" button would repeat for real.
  const [dryRunOf, setDryRunOf] = useState<RunRequest | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, r] = await Promise.all([api.getAnsible(), api.listRuns()]);
      setState(s);
      setRuns(r.runs);
      setQueued(r.queued);
      setError(null);
      setPlaybook((p) => p || s.playbooks[0]?.name || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the backup server");
    }
  }, []);

  useEffect(() => {
    if (allowed) void load();
  }, [allowed, load]);

  // Follow the current run until it is done.
  useEffect(() => {
    if (!current || current.state === "done" || current.state === "failed") return;
    const t = setTimeout(async () => {
      try {
        const r = await api.getRun(current.id, offset.current);
        if (r.output) setOutput((o) => o + r.output);
        offset.current = r.next_offset ?? offset.current;
        setCurrent(r);
        if (r.state === "done" || r.state === "failed") void load();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Lost the run");
      }
    }, 1500);
    return () => clearTimeout(t);
  }, [current, load]);

  const varsObject = useMemo(() => {
    const out: Record<string, string> = {};
    for (const raw of vars.split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      const at = line.indexOf("=");
      if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).trim();
    }
    return out;
  }, [vars]);

  function request(go: boolean): RunRequest {
    if (action === "run") return { action, limit: limit.trim(), playbook, vars: varsObject, go };
    if (action === "lines") {
      return {
        action,
        limit: limit.trim(),
        lines: lines.split("\n").map((l) => l.trim()).filter(Boolean),
        parents: parents.trim(),
        go,
      };
    }
    return { action, limit: limit.trim(), command: command.trim() };
  }

  async function start(body: RunRequest) {
    setStarting(true);
    setError(null);
    try {
      const { id } = await api.startRun(body);
      offset.current = 0;
      setOutput("");
      setCurrent({ id, state: "queued", ...body });
      setDryRunOf(body.action !== "show" && !body.go ? body : null);
      void load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the run");
    } finally {
      setStarting(false);
    }
  }

  async function openRun(id: string) {
    try {
      const r = await api.getRun(id, 0);
      offset.current = r.next_offset ?? 0;
      setOutput(r.output ?? "");
      setCurrent(r);
      setDryRunOf(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open the run");
    }
  }

  if (!allowed) {
    return <div className="p-6 text-sm text-muted-foreground">Ansible is for platform admins only.</div>;
  }

  const finished = current && (current.state === "done" || current.state === "failed");
  const canGo = finished && dryRunOf && current?.state === "done";

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/admin/range" className="text-xs text-comp-text-dim inline-flex items-center gap-1">
            <ArrowLeft className="w-3 h-3" /> Range inventory
          </Link>
          <h1 className="text-2xl font-semibold">Ansible</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            Change the range network gear with rangeplay on the backup server. Every change starts as a dry run
            that shows what would change and changes nothing; then you choose to do it. One run at a time, and
            every run is logged on the backup server and in the admin log. Changed devices are backed up right
            after.
          </p>
        </div>
        <Button variant="outline" onClick={() => void load()}>
          <RefreshCw className="w-4 h-4 mr-1" /> Check again
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm whitespace-pre-wrap">
          {error}
        </div>
      )}

      {state && !state.installed && (
        <Panel>
          <PanelBody className="text-sm text-comp-text-dim">
            rangeplay is not installed on the backup server. Install it there from the range repo
            (<code>assets/white/ansible/install.sh --go</code>).
          </PanelBody>
        </Panel>
      )}
      {state?.note && <p className="text-sm text-comp-text-dim">{state.note}</p>}

      <section className="space-y-3">
        <SectionHead label="New change" />
        <Panel>
          <PanelBody className="space-y-3 text-sm">
            <div className="flex flex-wrap gap-3">
              <select
                aria-label="What to do"
                className={SELECT_CLASS}
                value={action}
                onChange={(e) => setAction(e.target.value as RunAction)}
              >
                {(Object.keys(ACTION_WORDS) as RunAction[]).map((a) => (
                  <option key={a} value={a}>
                    {ACTION_WORDS[a]}
                  </option>
                ))}
              </select>
              {action === "run" && (
                <select
                  aria-label="Playbook"
                  className={SELECT_CLASS}
                  value={playbook}
                  onChange={(e) => setPlaybook(e.target.value)}
                >
                  {(state?.playbooks ?? []).map((p) => (
                    <option key={p.name} value={p.name}>
                      {p.name}
                      {p.about ? `: ${p.about}` : ""}
                    </option>
                  ))}
                </select>
              )}
              <Input
                className="w-72 font-comp-mono"
                placeholder="Devices: core, seat_101, team_red, firepower"
                value={limit}
                onChange={(e) => setLimit(e.target.value)}
                list="ansible-groups"
                aria-label="Devices"
              />
              <datalist id="ansible-groups">
                {(state?.groups ?? []).map((g) => (
                  <option key={g.name} value={g.name}>{`${g.hosts.length} device(s)`}</option>
                ))}
                {(state?.hosts ?? []).map((h) => (
                  <option key={h.name} value={h.name}>{h.address}</option>
                ))}
              </datalist>
            </div>
            <p className="text-xs text-comp-text-dim">
              Devices: a device, a group (ios, asa, firepower, edge, seat_101, team_red) or several with{" "}
              <code>:</code> between them, like <code>seat_101:seat_102</code>. <code>all</code> means every device.
            </p>

            {action === "run" && (
              <div className="space-y-1">
                <Textarea
                  className="font-comp-mono text-sm"
                  rows={2}
                  placeholder="dw_syslog_server=172.16.12.30   (optional, one per line)"
                  value={vars}
                  onChange={(e) => setVars(e.target.value)}
                />
                <p className="text-xs text-comp-text-dim">Settings for the playbook: names start with dw_.</p>
              </div>
            )}
            {action === "lines" && (
              <div className="space-y-2">
                <Textarea
                  className="font-comp-mono text-sm"
                  rows={4}
                  placeholder={"logging host 172.16.12.30\nntp server 172.16.11.123"}
                  value={lines}
                  onChange={(e) => setLines(e.target.value)}
                />
                <Input
                  className="font-comp-mono"
                  placeholder='Inside a section (optional), like "interface GigabitEthernet1/0/1"'
                  value={parents}
                  onChange={(e) => setParents(e.target.value)}
                />
              </div>
            )}
            {action === "show" && (
              <Input
                className="font-comp-mono"
                value={command}
                onChange={(e) => setCommand(e.target.value)}
                aria-label="Show command"
              />
            )}

            <Button onClick={() => void start(request(false))} disabled={starting || !limit.trim() || !state?.installed}>
              <Play className="w-4 h-4 mr-1" />
              {action === "show" ? "Run it (changes nothing)" : "Dry run (changes nothing)"}
            </Button>
          </PanelBody>
        </Panel>
      </section>

      {current && (
        <section className="space-y-3">
          <SectionHead label={`Run ${describe(current)}`} />
          <Panel>
            <PanelBody className="space-y-3 text-sm">
              <p className={current.state === "failed" ? "text-destructive" : "text-comp-text-dim"}>
                {current.state === "queued" && "Waiting for the backup server to start it…"}
                {current.state === "running" && "Running…"}
                {current.state === "done" &&
                  (current.changed?.length
                    ? `${current.go ? "Changed" : "Would change"}: ${current.changed.join(", ")}`
                    : "Nothing to change.")}
                {current.state === "failed" && `Failed${current.error ? `: ${current.error}` : ` (exit code ${current.rc})`}`}
              </p>
              <pre className="max-h-[28rem] overflow-auto rounded-md bg-black/40 p-3 font-comp-mono text-xs whitespace-pre-wrap">
                {output || " "}
              </pre>
              {canGo && current.changed && current.changed.length > 0 && (
                <div className="rounded-md border border-comp-signal/40 p-3 space-y-2">
                  <p>
                    That was a dry run. Doing it for real changes {current.changed.length} device(s):{" "}
                    <span className="font-comp-mono">{current.changed.join(", ")}</span>.
                  </p>
                  <Button
                    variant="destructive"
                    disabled={starting}
                    onClick={() => dryRunOf && void start({ ...dryRunOf, go: true })}
                  >
                    Do it on {current.changed.length} device(s)
                  </Button>
                </div>
              )}
            </PanelBody>
          </Panel>
        </section>
      )}

      <section className="space-y-3">
        <SectionHead label="Recent runs" count={runs.length + queued.length} />
        <Panel>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase tracking-wide text-comp-text-dim">
                <tr className="border-b border-comp-line">
                  <th className="px-3 py-2">When</th>
                  <th className="px-3 py-2">Who</th>
                  <th className="px-3 py-2">What</th>
                  <th className="px-3 py-2">Result</th>
                  <th className="px-3 py-2" aria-label="Open" />
                </tr>
              </thead>
              <tbody>
                {queued.map((q) => (
                  <tr key={q.id} className="border-b border-comp-line">
                    <td className="px-3 py-2" colSpan={4}>
                      Waiting to start ({q.id})
                    </td>
                    <td />
                  </tr>
                ))}
                {runs.map((r) => (
                  <tr key={r.id} className="border-b border-comp-line last:border-0">
                    <td className="px-3 py-2 whitespace-nowrap">{when(r.started_at)}</td>
                    <td className="px-3 py-2 text-comp-text-dim">{r.by}</td>
                    <td className="px-3 py-2 font-comp-mono text-xs">{describe(r)}</td>
                    <td className={`px-3 py-2 ${r.state === "failed" ? "text-destructive" : ""}`}>
                      {r.state === "done"
                        ? r.changed?.length
                          ? `${r.go ? "Changed" : "Would change"} ${r.changed.length}`
                          : "No change"
                        : r.state}
                    </td>
                    <td className="px-3 py-2 text-right">
                      <Button size="sm" variant="ghost" onClick={() => void openRun(r.id)}>
                        Output
                      </Button>
                    </td>
                  </tr>
                ))}
                {!runs.length && !queued.length && (
                  <tr>
                    <td className="px-3 py-2 text-comp-text-dim" colSpan={5}>
                      No runs yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      </section>
    </div>
  );
}
