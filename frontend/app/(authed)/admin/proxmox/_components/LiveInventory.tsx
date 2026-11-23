"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { LiveGuest, LiveInventory as Live } from "@/lib/api/infrastructure";
import type { ProxmoxNode } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";

const gb = (b: number | null) =>
  b == null ? "—" : `${(b / 1024 ** 3).toFixed(b < 1024 ** 3 ? 1 : 0)} GB`;

function uptime(s: number | null) {
  if (!s) return "—";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
}

function GuestTable({ rows, templates }: { rows: LiveGuest[]; templates?: boolean }) {
  return (
    <div className="rounded-md border overflow-hidden">
      <table className="w-full text-sm">
        <thead className="bg-muted/40">
          <tr>
            <th className="px-3 py-2 text-left">ID</th>
            <th className="px-3 py-2 text-left">Name</th>
            <th className="px-3 py-2 text-left">Type</th>
            {!templates && <th className="px-3 py-2 text-left">State</th>}
            <th className="px-3 py-2 text-right">CPUs</th>
            <th className="px-3 py-2 text-right">Memory</th>
            {!templates && <th className="px-3 py-2 text-right">Uptime</th>}
            <th className="px-3 py-2 text-left">ForgeRange</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => (
            <tr key={`${g.type}-${g.vmid}`} className="border-t">
              <td className="px-3 py-2">{g.vmid}</td>
              <td className="px-3 py-2">{g.name ?? "—"}</td>
              <td className="px-3 py-2 text-muted-foreground">{g.type}</td>
              {!templates && <td className="px-3 py-2">{g.status ?? "—"}</td>}
              <td className="px-3 py-2 text-right">{g.cpus ?? "—"}</td>
              <td className="px-3 py-2 text-right text-muted-foreground">
                {templates ? gb(g.mem_max) : `${gb(g.mem_used)} / ${gb(g.mem_max)}`}
              </td>
              {!templates && (
                <td className="px-3 py-2 text-right text-muted-foreground">
                  {g.status === "running" ? uptime(g.uptime_s) : "—"}
                </td>
              )}
              <td className="px-3 py-2 text-muted-foreground">
                {g.recorded ? "provisioned by ForgeRange" : ""}
              </td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={8} className="px-3 py-4 text-center text-muted-foreground">
                None.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

function NodeLive({ node }: { node: ProxmoxNode }) {
  const [live, setLive] = useState<Live | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [at, setAt] = useState<Date | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setLive(await api.getLiveInventory(node.id));
      setAt(new Date());
    } catch (err) {
      setLive(null);
      setError(err instanceof Error ? err.message : "Failed to read from Proxmox");
    } finally {
      setLoading(false);
    }
  }, [node.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const running = live?.guests.filter((g) => g.status === "running").length ?? 0;

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold">{node.name ?? node.ip_address}</h3>
          <p className="text-sm text-muted-foreground">
            {live
              ? `${live.guests.length} guests (${running} running), ${live.templates.length} templates`
              : loading
                ? "Reading from Proxmox…"
                : "Not available"}
            {at ? ` · read ${at.toLocaleTimeString()}` : ""}
          </p>
        </div>
        <Button variant="ghost" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw className="w-4 h-4 mr-1" />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      {live && (
        <>
          <div className="space-y-1">
            <h4 className="text-sm font-medium">Guests</h4>
            <GuestTable rows={live.guests} />
          </div>
          <div className="space-y-1">
            <h4 className="text-sm font-medium">Templates</h4>
            <GuestTable rows={live.templates} templates />
          </div>
        </>
      )}
    </section>
  );
}

export function LiveInventory({ nodes }: { nodes: ProxmoxNode[] }) {
  if (nodes.length === 0) return null;
  return (
    <div className="space-y-8">
      {nodes.map((n) => (
        <NodeLive key={n.id} node={n} />
      ))}
    </div>
  );
}
