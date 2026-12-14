"use client";

// The range equipment a team has (seat firewalls, mostly). A device belongs
// to one team at a time: choosing one that another team has moves it here.

import { useCallback, useEffect, useMemo, useState } from "react";
import { ManageLink, SshLinksHelp } from "@/components/range/ManageLink";

import { api } from "@/lib/api";
import type { Equipment } from "@/lib/api/teamEquipment";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Server } from "lucide-react";

// How a device is recognized in the classroom: Proxmox servers by their
// management address (that is the label on the box), everything else by its
// outside network.
function pickerLabel(e: Equipment): string {
  if (e.kind === "hypervisor" && e.mgmt_address) return e.mgmt_address;
  return e.seat_network ?? "";
}

export function TeamEquipment({ teamId, canWrite }: { teamId: string; canWrite: boolean }) {
  const [items, setItems] = useState<Equipment[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [open, setOpen] = useState(false);
  const [all, setAll] = useState<Equipment[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [showAll, setShowAll] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setItems((await api.getTeamEquipment(teamId)) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load equipment");
    }
  }, [teamId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function openPicker() {
    setError(null);
    try {
      const list = (await api.listAssignableEquipment()) ?? [];
      setAll(list);
      setChosen(new Set(items.map((i) => i.id)));
      setShowAll(false);
      setOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the range devices");
    }
  }

  const shown = useMemo(
    () => all.filter((e) => showAll || e.zone === "seat" || chosen.has(e.id)),
    [all, showAll, chosen]
  );

  function toggle(id: string) {
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function save() {
    setSaving(true);
    setError(null);
    try {
      setItems((await api.setTeamEquipment(teamId, [...chosen])) ?? []);
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  const moving = shown.filter((e) => chosen.has(e.id) && e.team_id && e.team_id !== teamId);

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold">Equipment</h2>
          <p className="text-sm text-muted-foreground">
            Range devices this team uses. rangeplay groups them as one team (teams.csv).
          </p>
        </div>
        <Button variant="outline" disabled={!canWrite} onClick={() => void openPicker()}>
          <Server className="w-4 h-4 mr-1" />
          Choose equipment
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Device</th>
              <th className="px-3 py-2 text-left">Seat network</th>
              <th className="px-3 py-2 text-left">Manage it at</th>
              <th className="px-3 py-2 text-left">Status</th>
            </tr>
          </thead>
          <tbody>
            {items.map((e) => (
              <tr key={e.id} className="border-t">
                <td className="px-3 py-2 font-medium">{e.name}</td>
                <td className="px-3 py-2 font-mono">{e.seat_network ?? "—"}</td>
                <td className="px-3 py-2 font-mono">
                  <ManageLink kind={e.kind} address={e.mgmt_address} />
                </td>
                <td className="px-3 py-2 text-muted-foreground">{e.status.replace("_", " ")}</td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={4} className="px-3 py-4 text-center text-muted-foreground">
                  No equipment yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {items.length > 0 && <SshLinksHelp />}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Choose this team&apos;s equipment</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 py-2 text-sm">
            <label className="flex items-center gap-2 text-muted-foreground">
              <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
              Show every device, not only blue firewalls
            </label>
            <ul className="divide-y rounded-md border">
              {shown.map((e) => {
                const taken = e.status.endsWith("(taken)");
                return (
                  <li key={e.id} className="flex items-center gap-3 px-3 py-2">
                    <input
                      type="checkbox"
                      id={`eq-${e.id}`}
                      checked={chosen.has(e.id)}
                      disabled={taken}
                      onChange={() => toggle(e.id)}
                    />
                    <label htmlFor={`eq-${e.id}`} className="flex-1">
                      <span className="font-medium">{e.name}</span>{" "}
                      <span className="font-mono text-muted-foreground">{pickerLabel(e)}</span>
                      {e.status === "not_deployed" && (
                        <span className="text-muted-foreground"> · not deployed</span>
                      )}
                    </label>
                    <span className="text-xs text-muted-foreground">
                      {taken
                        ? "another organization"
                        : e.team_id && e.team_id !== teamId
                          ? e.team_name
                          : ""}
                    </span>
                  </li>
                );
              })}
              {shown.length === 0 && (
                <li className="px-3 py-4 text-center text-muted-foreground">
                  No devices. Add them on the Range Inventory page first.
                </li>
              )}
            </ul>
            {moving.length > 0 && (
              <p className="text-muted-foreground">
                Moves here from another team: {moving.map((e) => `${e.name} (${e.team_name})`).join(", ")}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void save()} disabled={saving}>
              {saving ? "Saving…" : `Save (${chosen.size})`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
