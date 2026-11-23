"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type {
  GuestPurpose,
  LiveGuest,
  LiveInventory as Live,
} from "@/lib/api/infrastructure";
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

type OnMark = (g: LiveGuest, purpose: GuestPurpose | "", group: string) => void;

// Purpose: how ForgeRange treats this guest. Platform and development guests
// are never stopped or destroyed by ForgeRange and are not offered as targets.
function PurposeCell({ g, onMark }: { g: LiveGuest; onMark: OnMark }) {
  const [group, setGroup] = useState(g.mark?.group_name ?? "");
  const purpose = g.mark?.purpose ?? "";
  return (
    <div className="space-y-1">
      <select
        aria-label={`Purpose of ${g.name ?? g.vmid}`}
        className="rounded-md border bg-background px-2 py-1 text-sm"
        value={purpose}
        onChange={(e) => {
          const next = e.target.value as GuestPurpose | "";
          // Only development and city carry a group; drop it for platform.
          onMark(g, next, next === "platform" ? "" : group);
        }}
      >
        <option value="">Unmarked</option>
        <option value="platform">Platform</option>
        <option value="development">Development</option>
        <option value="city">City</option>
      </select>
      {(purpose === "development" || purpose === "city") && (
        <input
          aria-label={`Group for ${g.name ?? g.vmid}`}
          className="block w-full rounded-md border bg-background px-2 py-1 text-xs"
          placeholder={purpose === "city" ? "Group, e.g. MQTT" : "Group, e.g. Bloodhound lab"}
          value={group}
          onChange={(e) => setGroup(e.target.value)}
          onBlur={() => {
            if (group !== (g.mark?.group_name ?? "")) onMark(g, purpose, group);
          }}
        />
      )}
      {g.mark?.name_changed && (
        <div
          className="text-xs text-muted-foreground"
          title="The name differs from when this guest was marked. Proxmox may have reused the id. Protection still applies."
        >
          name changed since marked
        </div>
      )}
    </div>
  );
}

function GuestTable({
  rows,
  templates,
  onMark,
}: {
  rows: LiveGuest[];
  templates?: boolean;
  onMark?: OnMark;
}) {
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
            {!templates && <th className="px-3 py-2 text-left">Purpose</th>}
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
              {!templates && onMark && (
                <td className="px-3 py-2">
                  <PurposeCell g={g} onMark={onMark} />
                </td>
              )}
              <td className="px-3 py-2 text-muted-foreground">
                {g.recorded ? "provisioned by ForgeRange" : ""}
              </td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={9} className="px-3 py-4 text-center text-muted-foreground">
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

  const mark: OnMark = async (g, purpose, group) => {
    setError(null);
    try {
      if (purpose === "") await api.unmarkGuest(node.id, g.vmid);
      else
        await api.markGuest(node.id, g.vmid, {
          purpose,
          group_name: group.trim() || null,
        });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the mark");
    }
    await load();
  };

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
            <p className="text-xs text-muted-foreground">
              Platform runs ForgeRange. Development is where you build and test
              targets and labs. City runs the cyber city. Both are protected from power-off and removal by
              ForgeRange, and neither is offered as a target or experience VM.
            </p>
            <GuestTable rows={live.guests} onMark={mark} />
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
