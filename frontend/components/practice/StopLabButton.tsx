"use client";

// The Stop button for a student's own lab. It asks first, because Stop removes
// the machines and there is no way back into the run. Every place a student
// can stop a lab uses this button, so none of them stops on one click.

import { useRef, useState } from "react";
import { Square } from "lucide-react";

import { api } from "@/lib/api";
import type { PracticeRun } from "@/lib/api/practice";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog-base";

function whatStops(run: PracticeRun): string {
  if (run.state === "queued") return "You will lose your place in line. Nothing has been built yet.";
  if (run.state === "starting") return "Your machines are still being built. They will be removed as soon as they are ready.";
  return (
    `Your machines and everything on them will be removed. You can't come back to this run. ` +
    `Your score so far is saved: ${run.score} of ${run.total_points} points.`
  );
}

export function StopLabButton({
  run,
  onChange,
  className,
  label = "Stop",
}: {
  run: PracticeRun;
  onChange: (run: PracticeRun) => void;
  className?: string;
  label?: string;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const keepRef = useRef<HTMLButtonElement>(null);

  function ask() {
    setError(null);
    setOpen(true);
  }

  async function stop() {
    setBusy(true);
    setError(null);
    try {
      const next = await api.stopPracticeRun(run.id);
      setOpen(false);
      onChange(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not stop the lab");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" onClick={ask} className={className}>
        <Square className="h-3.5 w-3.5" aria-hidden /> {label}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          showCloseButton={false}
          className="border-comp-line-strong bg-comp-panel text-comp-text sm:max-w-md"
          // Start on the safe button, so a stray Enter keeps the lab.
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            keepRef.current?.focus();
          }}
        >
          <DialogTitle>Stop this lab?</DialogTitle>
          <DialogDescription className="text-comp-text-dim">{whatStops(run)}</DialogDescription>
          {error && (
            <p className="text-sm text-comp-signal" role="alert">
              {error}
            </p>
          )}
          <div className="flex flex-wrap justify-end gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void stop()}
              className="rounded-sm border border-comp-line px-3 py-1.5 text-sm hover:border-comp-line-strong disabled:opacity-60"
            >
              {busy ? "Stopping…" : "Stop the lab"}
            </button>
            <button
              ref={keepRef}
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-sm border border-comp-line-strong bg-comp-panel-alt px-3 py-1.5 text-sm font-semibold"
            >
              Keep working
            </button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
