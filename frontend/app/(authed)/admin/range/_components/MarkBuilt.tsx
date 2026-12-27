"use client";

// "These say planned, but they answer": lists devices whose status is behind
// what the live check found, and marks the ticked ones Built. A person
// confirms, because an answer only proves that something uses the address.

import { useState } from "react";

import { api } from "@/lib/api";
import type { RangeAsset, RangeStatus } from "@/lib/api/rangeAssets";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";

import { STATUS_LABEL } from "./labels";

function behind(assets: RangeAsset[], live: RangeStatus | null): RangeAsset[] {
  return assets.filter(
    (a) =>
      (a.status === "planned" || a.status === "building") &&
      // The grey build sets the status of its own boxes when it finishes.
      !(a.added_by === "core_build" && a.status === "building") &&
      live?.assets[a.id]?.reach === "up"
  );
}

export function MarkBuilt({
  assets,
  live,
  onDone,
}: {
  assets: RangeAsset[];
  live: RangeStatus | null;
  onDone: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [left, setLeft] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const rows = behind(assets, live);
  const chosen = rows.filter((a) => !left.has(a.id));
  if (!rows.length && !open) return null;

  async function save() {
    setSaving(true);
    setError(null);
    try {
      for (const a of chosen) await api.updateRangeAsset(a.id, { status: "built" });
      await onDone();
      setOpen(false);
    } catch (err) {
      await onDone();
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-3 rounded-md border border-comp-line px-3 py-2 text-sm">
        <span>
          {rows.length === 1
            ? "1 device is marked planned or being built, but it is answering."
            : `${rows.length} devices are marked planned or being built, but they are answering.`}
        </span>
        <Button
          size="sm"
          variant="outline"
          className="ml-auto"
          onClick={() => {
            setLeft(new Set());
            setError(null);
            setOpen(true);
          }}
        >
          Mark as built…
        </Button>
      </div>

      <Dialog open={open} onOpenChange={(o) => !saving && setOpen(o)}>
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Mark these as built?</DialogTitle>
            <DialogDescription>
              Something answers at each of these addresses. Untick any that you know are not finished.
              This only changes the list, not the devices.
            </DialogDescription>
          </DialogHeader>
          <ul className="divide-y divide-comp-line rounded-md border border-comp-line text-sm">
            {rows.map((a) => (
              <li key={a.id}>
                <label className="flex items-center gap-3 px-3 py-2">
                  <input
                    type="checkbox"
                    checked={!left.has(a.id)}
                    disabled={saving}
                    onChange={(e) => {
                      const next = new Set(left);
                      if (e.target.checked) next.delete(a.id);
                      else next.add(a.id);
                      setLeft(next);
                    }}
                  />
                  <span className="font-medium">{a.name}</span>
                  <span className="font-comp-mono text-xs text-comp-text-dim">{a.mgmt_address}</span>
                  <span className="ml-auto text-xs text-comp-text-faint">{STATUS_LABEL[a.status]}</span>
                </label>
              </li>
            ))}
          </ul>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={() => void save()} disabled={saving || !chosen.length}>
              {saving ? "Saving…" : `Mark ${chosen.length} as built`}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
