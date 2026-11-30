"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { ImportResult } from "@/lib/api/rangeAssets";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

// Two steps on purpose: "Check file" shows what would change and saves
// nothing; "Import" saves. If any row has an error, nothing is saved.
export function ImportDialog({
  open,
  onOpenChange,
  onImported,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImported: () => void;
}) {
  const [csv, setCsv] = useState<string | null>(null);
  const [fileName, setFileName] = useState("");
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setCsv(null);
    setFileName("");
    setPreview(null);
    setError(null);
  }, [open]);

  async function pick(file: File | undefined) {
    setPreview(null);
    setError(null);
    if (!file) return;
    setFileName(file.name);
    const text = await file.text();
    setCsv(text);
    await run(text, false);
  }

  async function run(text: string, apply: boolean) {
    setBusy(true);
    setError(null);
    try {
      const result = await api.importRangeAssets(text, apply);
      setPreview(result);
      if (result.applied) {
        onImported();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  const changes = preview ? preview.created.length + preview.updated.length : 0;
  const canApply = !!csv && !!preview && !preview.applied && !preview.errors.length && changes > 0;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Import the inventory from a CSV file</DialogTitle>
        </DialogHeader>

        <div className="space-y-3 py-2 text-sm">
          <p className="text-muted-foreground">
            Devices are matched by name: new names are added, known names are
            updated, and devices that are not in the file are left alone. You
            see what will change before anything is saved.
          </p>

          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => void pick(e.target.files?.[0])}
            className="block w-full text-sm"
          />

          {error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 whitespace-pre-wrap">
              {error}
            </div>
          )}

          {busy && <p className="text-muted-foreground">Checking {fileName}…</p>}

          {preview && (
            <div className="space-y-2 rounded-md border px-3 py-2">
              {preview.applied ? (
                <p className="font-medium">
                  Saved: {preview.created.length} added, {preview.updated.length} updated.
                </p>
              ) : (
                <p className="font-medium">
                  {fileName}: {preview.created.length} to add,{" "}
                  {preview.updated.length} to update, {preview.unchanged.length} unchanged.
                </p>
              )}
              {preview.created.length > 0 && (
                <p className="text-muted-foreground">Add: {preview.created.join(", ")}</p>
              )}
              {preview.updated.length > 0 && (
                <p className="text-muted-foreground">Update: {preview.updated.join(", ")}</p>
              )}
              {preview.errors.length > 0 && (
                <div className="text-destructive">
                  <p className="font-medium">
                    Fix these rows first. Nothing will be saved until the file has no errors.
                  </p>
                  <ul className="list-disc pl-5">
                    {preview.errors.map((e) => (
                      <li key={e.line}>
                        Line {e.line}
                        {e.name ? ` (${e.name})` : ""}: {e.message}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {preview?.applied ? "Close" : "Cancel"}
          </Button>
          <Button onClick={() => csv && void run(csv, true)} disabled={!canApply || busy}>
            Import {changes > 0 ? `${changes} device${changes === 1 ? "" : "s"}` : ""}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
