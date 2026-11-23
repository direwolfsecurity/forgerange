"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { Inventory, VmRecord } from "@/lib/api/infrastructure";
import { Button } from "@/components/ui/button";

// A VM record can be culled unless it is tied to session history.
const cullable = (v: VmRecord) => v.allocations === 0;

export function ProvisioningLog() {
  const [inv, setInv] = useState<Inventory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      setInv(await api.getInventory());
      setSelected(new Set());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load inventory");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const culls = useMemo(() => (inv?.vms ?? []).filter(cullable), [inv]);

  function toggle(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  // Ask Proxmox, per node, which records match nothing on the server, and
  // select those that may be deleted. Nothing is deleted until "Delete
  // selected"; a node that cannot be read contributes nothing (never "all stale").
  async function selectStale() {
    if (!inv) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    const nodeIds = [...new Set(inv.vms.map((v) => v.node_id))];
    const deletable = new Set(culls.map((v) => v.id));
    const picked = new Set<string>();
    const unreadable: string[] = [];
    for (const nodeId of nodeIds) {
      try {
        const r = await api.getStaleRecords(nodeId);
        r.record_ids.filter((id) => deletable.has(id)).forEach((id) => picked.add(id));
      } catch (err) {
        const name = inv.vms.find((v) => v.node_id === nodeId)?.node_name ?? nodeId;
        unreadable.push(`${name}: ${err instanceof Error ? err.message : "failed"}`);
      }
    }
    setSelected(picked);
    setBusy(false);
    setNotice(
      `${picked.size} stale record(s) selected. Review, then Delete selected.`
    );
    if (unreadable.length) setError(`Could not check ${unreadable.join("; ")}`);
  }

  async function cullSelected() {
    if (selected.size === 0) return;
    if (
      !confirm(
        `Delete ${selected.size} VM record(s) from ForgeRange? The VMs on the Proxmox server are not touched.`
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    let done = 0;
    const failures: string[] = [];
    for (const id of selected) {
      try {
        await api.cullVmRecord(id);
        done += 1;
      } catch (err) {
        failures.push(err instanceof Error ? err.message : "failed");
      }
    }
    setBusy(false);
    setNotice(`Deleted ${done} record(s).`);
    if (failures.length) setError(`${failures.length} failed: ${failures[0]}`);
    await load();
  }

  async function release(id: string) {
    setError(null);
    setNotice(null);
    try {
      await api.releaseBridge(id);
      setNotice("Bridge released.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Release failed");
    }
    await load();
  }

  if (!inv) {
    return (
      <div className="text-sm text-muted-foreground">
        {error ?? "Loading inventory…"}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}
      {notice && <div className="rounded-md border px-3 py-2 text-sm">{notice}</div>}

      {/* ---------------- VM records ---------------- */}
      <section className="space-y-3">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">
              Provisioning log: VM records ({inv.vms.length})
            </h2>
            <p className="text-sm text-muted-foreground">
              A history of what ForgeRange recorded when it provisioned VMs for
              sessions. It is not what is on the server now (see Live
              inventory above), and the same VM ID can appear more than once.
              Deleting a record never touches the server. A record tied to
              session history cannot be deleted.
            </p>
          </div>
          <div className="flex gap-2 shrink-0">
            <Button
              variant="ghost"
              onClick={selectStale}
              disabled={busy || culls.length === 0}
              title="Ask Proxmox which records match no VM on the server"
            >
              Select stale
            </Button>
            <Button
              variant="ghost"
              onClick={() => setSelected(new Set(culls.map((v) => v.id)))}
              disabled={culls.length === 0}
            >
              Select all deletable
            </Button>
            <Button onClick={cullSelected} disabled={busy || selected.size === 0}>
              Delete selected ({selected.size})
            </Button>
          </div>
        </div>

        <div className="rounded-md border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/40">
              <tr>
                <th className="px-3 py-2 w-8" />
                <th className="px-3 py-2 text-left">Node</th>
                <th className="px-3 py-2 text-left">VM ID</th>
                <th className="px-3 py-2 text-left">Name</th>
                <th className="px-3 py-2 text-left">Role</th>
                <th className="px-3 py-2 text-left">Recorded state</th>
                <th className="px-3 py-2 text-left">IP</th>
                <th className="px-3 py-2 text-left">Recorded</th>
                <th className="px-3 py-2 text-left">Session</th>
              </tr>
            </thead>
            <tbody>
              {inv.vms.map((v) => (
                <tr key={v.id} className="border-t">
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label={`Select ${v.name ?? v.id}`}
                      disabled={!cullable(v)}
                      checked={selected.has(v.id)}
                      onChange={() => toggle(v.id)}
                    />
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">{v.node_name ?? "—"}</td>
                  <td className="px-3 py-2">{v.vm_id ?? v.ct_id ?? "—"}</td>
                  <td className="px-3 py-2">{v.name ?? "—"}</td>
                  <td className="px-3 py-2 text-muted-foreground">{v.role}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {v.power_state ?? "—"}
                    {v.is_managed ? "" : " (unmanaged)"}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {v.ip_addresses.join(", ") || "—"}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {new Date(v.created_at).toLocaleDateString()}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {v.in_use
                      ? "active session"
                      : v.allocations > 0
                        ? "history"
                        : "none"}
                  </td>
                </tr>
              ))}
              {inv.vms.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-3 py-4 text-center text-muted-foreground">
                    No VM records.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* ---------------- Bridges ---------------- */}
      <section className="space-y-3">
        <div>
          <h2 className="text-lg font-semibold">
            Network bridges ({inv.bridges.length})
          </h2>
          <p className="text-sm text-muted-foreground">
            Each running session holds one bridge. Release frees a bridge whose
            session has ended but was never freed. The bridge must already
            exist on the server.
          </p>
        </div>

        <div className="rounded-md border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/40">
              <tr>
                <th className="px-3 py-2 text-left">Node</th>
                <th className="px-3 py-2 text-left">Bridge</th>
                <th className="px-3 py-2 text-left">State</th>
                <th className="px-3 py-2 text-left">Held by session</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {inv.bridges.map((b) => (
                <tr key={b.id} className="border-t">
                  <td className="px-3 py-2 text-muted-foreground">{b.node_name ?? "—"}</td>
                  <td className="px-3 py-2">{b.name}</td>
                  <td className="px-3 py-2">{b.state}</td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {b.allocated_session_id
                      ? `${b.allocated_session_id.slice(0, 8)} (${b.session_state ?? "missing"})`
                      : "—"}
                  </td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={b.state !== "allocated"}
                      onClick={() => release(b.id)}
                    >
                      Release
                    </Button>
                  </td>
                </tr>
              ))}
              {inv.bridges.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-3 py-4 text-center text-muted-foreground">
                    No bridges configured.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
