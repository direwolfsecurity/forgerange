"use client";

// Make or edit a class: name, start and end dates, notes.

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { SchoolClass } from "@/lib/api/classes";
import type { Organization } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function ClassFormDialog({
  open,
  onOpenChange,
  editing,
  orgs,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: SchoolClass | null;
  // Platform admin on a multi-school server: choose the school.
  orgs: Organization[];
  onSaved: (id: string) => void;
}) {
  const [name, setName] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [notes, setNotes] = useState("");
  const [orgId, setOrgId] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(editing?.name ?? "");
    setStart(editing?.start_date ?? "");
    setEnd(editing?.end_date ?? "");
    setNotes(editing?.notes ?? "");
    setOrgId("");
    setError(null);
  }, [open, editing]);

  async function save() {
    setSaving(true);
    setError(null);
    const body = {
      name: name.trim(),
      start_date: start || null,
      end_date: end || null,
      notes,
    };
    try {
      const saved = editing
        ? await api.updateClass(editing.id, body)
        : await api.createClass({ ...body, org_id: orgId || null });
      onOpenChange(false);
      onSaved(saved.id);
    } catch (err) {
      setError(err instanceof Error ? err.message.replace(/^API error \d+: /, "") : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{editing ? "Edit class" : "New class"}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4 py-2">
          <div className="space-y-1">
            <Label htmlFor="class-name">Name</Label>
            <Input
              id="class-name"
              value={name}
              placeholder="Networking 1, Period 3"
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="class-start">Starts</Label>
              <Input id="class-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="class-end">Ends</Label>
              <Input id="class-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
            </div>
          </div>
          <p className="text-xs text-muted-foreground">
            The dates are for reports and for sorting current and past classes. They never lock anyone out.
          </p>
          {!editing && orgs.length > 1 && (
            <div className="space-y-1">
              <Label htmlFor="class-org">School</Label>
              <select
                id="class-org"
                className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm"
                value={orgId}
                onChange={(e) => setOrgId(e.target.value)}
              >
                <option value="">Choose…</option>
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="space-y-1">
            <Label htmlFor="class-notes">Notes</Label>
            <textarea
              id="class-notes"
              className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={() => void save()} disabled={saving || !name.trim()}>
            {saving ? "Saving…" : editing ? "Save" : "Make class"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
