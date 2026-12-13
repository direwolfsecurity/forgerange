"use client";

// The inventory is the one device list: this panel shows what ForgeRange
// sends the backup server (Oxidized's devices and rangeplay's teams), when it
// last went, and what the backup server did with it. It goes on its own a
// few seconds after any change; "Send now" sends it at once.
// No green here: green means territory held, nothing else (design rule).

import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { SyncState } from "@/lib/api/rangeAssets";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { Button } from "@/components/ui/button";
import { RefreshCw, Send } from "lucide-react";

function when(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export function BackupSyncPanel({ refreshKey }: { refreshKey: unknown }) {
  const [state, setState] = useState<SyncState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const first = useRef(true);

  const load = useCallback(async () => {
    try {
      setState(await api.getSync());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read the backup server state");
    }
  }, []);

  // On open, and again after a change to the list (it goes out a few seconds
  // later, then the backup server needs a moment to write it).
  useEffect(() => {
    if (first.current) {
      first.current = false;
      void load();
      return;
    }
    const t = setTimeout(() => void load(), 8000);
    return () => clearTimeout(t);
  }, [refreshKey, load]);

  async function sendNow() {
    setSending(true);
    try {
      await api.sendNow();
      setTimeout(() => void load(), 4000);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sending failed");
    } finally {
      setSending(false);
    }
  }

  if (error && !state) {
    return <p className="text-sm text-destructive">{error}</p>;
  }
  if (!state) return null;

  if (!state.configured) {
    return (
      <Panel>
        <PanelBody className="text-sm text-comp-text-dim">
          <strong className="text-comp-text">Backups and Ansible are not hooked up.</strong> Set{" "}
          <code>FORGERANGE_OXIDIZED_URL</code> and <code>FORGERANGE_OXIDIZED_TOKEN</code> (a token with the{" "}
          <code>control</code> scope, from <code>sudo bash install.sh --token forgerange control</code> on the
          backup server) in ForgeRange&apos;s <code>.env</code>, then restart ForgeRange.
        </PanelBody>
      </Panel>
    );
  }

  const sent = state.last_send;
  const server = state.server;
  const last = server.data?.last ?? null;
  const waiting = server.data?.waiting.length ?? 0;
  const fromFiles = last?.only_in_server_files ?? [];

  return (
    <Panel>
      <PanelBody className="space-y-2 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <strong>Backup server and Ansible:</strong>{" "}
            <span className="text-comp-text-dim">
              {state.devices.length} device(s) for Oxidized, {state.teams.length} team seat(s) for rangeplay.
            </span>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" onClick={() => void load()} aria-label="Check again">
              <RefreshCw className="w-4 h-4" />
            </Button>
            <Button size="sm" variant="outline" onClick={() => void sendNow()} disabled={sending}>
              <Send className="w-4 h-4 mr-1" />
              {sending ? "Sending…" : "Send now"}
            </Button>
          </div>
        </div>

        {sent && (
          <p className={sent.ok ? "text-comp-text-dim" : "text-destructive"}>
            {sent.ok
              ? `Last sent ${when(sent.time)} (by ${sent.by}).`
              : `Last send ${when(sent.time)} did not go through: ${sent.error}`}
          </p>
        )}
        {server.error && <p className="text-destructive">Backup server: {server.error}</p>}
        {waiting > 0 && <p className="text-comp-text-dim">The backup server is writing the newest list now…</p>}
        {last && (
          <p className={last.ok ? "text-comp-text-dim" : "text-destructive"}>
            {last.ok
              ? `The backup server took the list ${when(last.applied_at)}: Oxidized has ${last.devices_in_oxidized} device(s)` +
                (last.router_db_changed ? " (changed, reloaded)" : " (no change)") +
                `, rangeplay has ${last.team_rows} team seat(s).`
              : `The backup server could not use the last list: ${last.error}`}
            {last.note ? ` ${last.note}` : ""}
          </p>
        )}
        {fromFiles.length > 0 && (
          <p className="text-comp-text-dim">
            Still only in the backup server&apos;s own files (not in this inventory): {fromFiles.join(", ")}. Add them
            here with an Oxidized name and model, then empty <code>devices.local.csv</code> on the backup server.
          </p>
        )}
        {state.left_out.length > 0 && (
          <details>
            <summary className="cursor-pointer text-comp-text-dim">
              {state.left_out.length} device(s) with an Oxidized name are not sent
            </summary>
            <ul className="mt-1 space-y-0.5 text-xs">
              {state.left_out.map((d) => (
                <li key={d.name}>
                  <span className="font-comp-mono">{d.name}</span>: {d.why}
                </li>
              ))}
            </ul>
          </details>
        )}
      </PanelBody>
    </Panel>
  );
}
