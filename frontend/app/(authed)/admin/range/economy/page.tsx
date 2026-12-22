"use client";

// Range > Economy: connect the ClassCoin servers with the one file that
// build-economy.sh writes, see each resource, send the player list now, and
// get the one line that adds a Pi.
//
// Design rules: no green. A resource that is fine is plain text; a problem
// gets the destructive colour and its own words.

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import type { EconomyAdmin, EconomyAdminResource } from "@/lib/api/economy";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canOperateRange } from "@/lib/capabilities/infrastructure";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

function when(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function AddPi({ resource }: { resource: EconomyAdminResource }) {
  const [rig, setRig] = useState("");
  const [line, setLine] = useState<{ rig: string; command: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function make() {
    setBusy(true);
    setError(null);
    setLine(null);
    try {
      const { command } = await api.addEconomyRig(resource.id, rig);
      setLine({ rig, command });
      setRig("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void make();
        }}
      >
        <Input
          className="max-w-48"
          placeholder="miner1"
          value={rig}
          maxLength={20}
          onChange={(e) => setRig(e.target.value.toLowerCase())}
          aria-label={`Name of the new Pi for ${resource.label}`}
        />
        <Button size="sm" variant="outline" type="submit" disabled={busy || !rig}>
          {busy ? "Making…" : "Add a Pi"}
        </Button>
      </form>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {line && (
        <div className="space-y-1">
          <p className="text-sm text-comp-text-dim">
            Run this on the Pi for {line.rig}. It works once, for 24 hours.
          </p>
          <pre className="font-comp-mono text-xs bg-comp-panel-alt rounded p-2 whitespace-pre-wrap break-all">
            {line.command}
          </pre>
        </div>
      )}
    </div>
  );
}

function ResourceCard({ r }: { r: EconomyAdminResource }) {
  const sync = r.last_sync;
  const rigs = r.status.items ?? [];
  return (
    <Panel>
      <PanelBody className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg text-comp-text">{r.label}</h2>
          <a href={r.public_url} target="_blank" rel="noreferrer" className="font-comp-mono text-xs text-comp-text-dim hover:text-comp-text">
            {r.public_url}
          </a>
        </div>
        {r.status.error ? (
          <p className="text-sm text-destructive">Problem: {r.status.error}</p>
        ) : (
          <p className="text-sm text-comp-text">
            {r.status.paused ? "Mining is paused" : "Running"} · block {r.status.height ?? 0} ·{" "}
            {rigs.length === 0 ? "no Pis yet" : rigs.map((x) => `${x.name} ${x.state}`).join(", ")}
          </p>
        )}
        {sync && (
          <div className="text-sm text-comp-text-dim space-y-1">
            {sync.ok ? (
              <p>
                {sync.players} players, sent {when(r.last_sync_at)}
              </p>
            ) : (
              <p className="text-destructive">
                The last send ({when(r.last_sync_at)}) failed: {sync.error}
              </p>
            )}
            {(sync.skipped ?? []).map((s) => (
              <p key={s.alias} className="text-destructive">
                {s.alias} was left out: {s.reason}
              </p>
            ))}
            {(sync.same_handle ?? []).map((name) => (
              <p key={name} className="text-destructive">
                {name} was left out: another player has the same handle with other capitals
              </p>
            ))}
            {(sync.not_in_list ?? []).length > 0 && (
              <p>Still there but not in ForgeRange: {sync.not_in_list?.join(", ")}</p>
            )}
          </div>
        )}
        <AddPi resource={r} />
      </PanelBody>
    </Panel>
  );
}

export default function EconomyAdminPage() {
  const { capabilities } = useAppShell();
  const allowed = canOperateRange(capabilities);
  const [data, setData] = useState<EconomyAdmin | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const run = useCallback(async (name: string, work: () => Promise<EconomyAdmin>) => {
    setBusy(name);
    setError(null);
    try {
      setData(await work());
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => {
    if (allowed) void run("load", api.economyAdmin);
  }, [allowed, run]);

  async function loadFile(chosen: File) {
    let connection: unknown;
    try {
      connection = JSON.parse(await chosen.text());
    } catch {
      setError("That file is not JSON. Choose forgerange.json from build-economy.sh.");
      return;
    }
    await run("connect", () => api.connectEconomy(connection));
    window.dispatchEvent(new Event("forgerange:economy-changed"));
  }

  async function disconnect() {
    if (!window.confirm("Disconnect the economy? The servers and their players stay as they are.")) return;
    await run("disconnect", async () => {
      await api.disconnectEconomy();
      return api.economyAdmin();
    });
    window.dispatchEvent(new Event("forgerange:economy-changed"));
  }

  if (!allowed) {
    return <div className="p-6 text-sm text-comp-text-dim">Only range admins can use this page.</div>;
  }

  const connected = (data?.resources.length ?? 0) > 0;
  return (
    <div className="p-6 space-y-6 max-w-5xl">
      <div>
        <Link
          href="/admin/range"
          className="inline-flex items-center gap-1 font-comp-mono text-xs text-comp-text-dim hover:text-comp-text"
        >
          <ArrowLeft className="w-3 h-3" /> Range
        </Link>
        <div className="flex items-center justify-between mt-2">
          <h1 className="font-comp-display text-2xl text-comp-text">Economy</h1>
          <Button size="sm" variant="outline" onClick={() => void run("load", api.economyAdmin)} disabled={busy !== null}>
            <RefreshCw className="w-4 h-4 mr-1" /> Refresh
          </Button>
        </div>
        <p className="mt-1 text-sm text-comp-text-dim">
          The ClassCoin servers. ForgeRange sends them the player list after every change, and players open each
          resource from Play &gt; Economy without a second password.
        </p>
      </div>

      {error && (
        <p className="text-sm text-destructive" role="alert">
          {error}
        </p>
      )}

      {connected && data && (
        <div className="space-y-3">
          <SectionHead label="Resources" count={data.resources.length} />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-comp-text-dim">
              {data.players} players in ForgeRange, {data.wallets_linked} with a linked wallet.
            </p>
            <Button size="sm" onClick={() => void run("sync", api.syncEconomy)} disabled={busy !== null}>
              {busy === "sync" ? "Sending…" : "Send the player list now"}
            </Button>
          </div>
          {data.resources.map((r) => (
            <ResourceCard key={r.id} r={r} />
          ))}
        </div>
      )}

      {data && (
        <div className="space-y-3">
          <SectionHead label={connected ? "Connection" : "Connect"} />
          <Panel>
            <PanelBody className="space-y-3 text-sm text-comp-text-dim">
              <p>
                On the Proxmox host, <code>bash economy/build-economy.sh --go</code> writes{" "}
                <code>/root/classcoin-economy/forgerange.json</code> when its settings say{" "}
                <code>FORGERANGE=yes</code>. Load that file here{connected && " again after you add a resource"}.
              </p>
              <input
                ref={file}
                type="file"
                accept=".json,application/json"
                className="hidden"
                aria-label="forgerange.json"
                onChange={(e) => {
                  const chosen = e.target.files?.[0];
                  e.target.value = "";
                  if (chosen) void loadFile(chosen);
                }}
              />
              <div className="flex gap-2">
                <Button size="sm" variant={connected ? "outline" : "default"} onClick={() => file.current?.click()} disabled={busy !== null}>
                  {busy === "connect" ? "Connecting…" : "Load forgerange.json"}
                </Button>
                {connected && (
                  <Button size="sm" variant="outline" onClick={() => void disconnect()} disabled={busy !== null}>
                    Disconnect
                  </Button>
                )}
              </div>
              <p className="text-xs text-comp-text-faint">
                The file holds a limited token for each resource. It can manage players and Pis. It can&apos;t reset a
                chain. Delete your copy when you are done.
              </p>
            </PanelBody>
          </Panel>
        </div>
      )}
    </div>
  );
}
