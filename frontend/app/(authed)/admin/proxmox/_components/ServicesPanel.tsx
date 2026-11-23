"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { ServicesStatus } from "@/lib/api/infrastructure";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";

function ago(s: number | null) {
  if (s == null) return "never";
  if (s < 90) return `${Math.round(s)}s ago`;
  if (s < 5400) return `${Math.round(s / 60)}m ago`;
  return `${Math.round(s / 3600)}h ago`;
}

const STATE_TEXT = {
  alive: "running",
  stale: "not responding",
  never: "not started",
} as const;

// Reports the heartbeats of the background services. It cannot start or stop
// them: that is done on the server with systemctl. Plain text on purpose.
export function ServicesPanel() {
  const [data, setData] = useState<ServicesStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await api.getServicesStatus());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load service status");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const worker = data?.services.find((s) => s.service === "session_worker");
  const stuck = !!data && data.queue.queued > 0 && worker?.state !== "alive";

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-4">
        <p className="text-sm text-muted-foreground">
          Background services report in every 15 seconds. They are started and
          stopped on the server (systemctl), not from this page.
        </p>
        <Button variant="ghost" size="sm" onClick={() => void load()}>
          <RefreshCw className="w-4 h-4 mr-1" />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {stuck && data && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {data.queue.queued} session(s) are queued
          {data.queue.oldest_queued_age_s != null
            ? ` (oldest waiting ${ago(data.queue.oldest_queued_age_s).replace(" ago", "")})`
            : ""}{" "}
          and the session worker is {worker ? STATE_TEXT[worker.state] : "not started"}.
          Nothing will start them until it runs.
        </div>
      )}

      {data && (
        <div className="rounded-md border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/40">
              <tr>
                <th className="px-3 py-2 text-left">Service</th>
                <th className="px-3 py-2 text-left">State</th>
                <th className="px-3 py-2 text-left">Last heard from</th>
                <th className="px-3 py-2 text-left">Last cycle</th>
                <th className="px-3 py-2 text-left">Host</th>
              </tr>
            </thead>
            <tbody>
              {data.services.map((s) => (
                <tr key={s.service} className="border-t">
                  <td className="px-3 py-2">{s.label}</td>
                  <td className="px-3 py-2">
                    {STATE_TEXT[s.state]}
                    {s.state === "alive" && s.detail.busy ? " (working)" : ""}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">{ago(s.age_s)}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {s.detail.last_cycle_at
                      ? new Date(s.detail.last_cycle_at).toLocaleTimeString()
                      : "—"}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {s.host ? `${s.host} (pid ${s.pid})` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
