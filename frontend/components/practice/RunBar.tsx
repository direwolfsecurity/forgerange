"use client";

// The student's lab while it is going: where it stands, time left, and
// Console / +30 min / Stop. Shown on the lab page.

import Link from "next/link";
import { Clock, Monitor, Square } from "lucide-react";

import { api } from "@/lib/api";
import type { PracticeRun } from "@/lib/api/practice";
import { Panel, PanelBody } from "@/components/competition";
import { clock } from "./useRun";

export function RunBar({
  run,
  secondsLeft,
  onChange,
}: {
  run: PracticeRun;
  secondsLeft: number | null;
  onChange: (run: PracticeRun) => void;
}) {
  async function act(kind: "extend" | "stop") {
    const next = kind === "extend" ? await api.extendPracticeRun(run.id) : await api.stopPracticeRun(run.id);
    onChange(next);
  }

  const busy = run.state === "queued" || run.state === "starting" || run.state === "stopping";
  return (
    <Panel>
      <PanelBody className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-0.5">
          <p className="text-sm font-semibold">
            {run.state === "running" ? "Your lab is running" : run.failed ? "Your lab did not start" : "Your lab"}
            <span className="ml-2 font-normal text-comp-text-dim">{run.level_name}</span>
          </p>
          <p className="text-sm text-comp-text-dim" aria-live="polite">
            {run.state === "queued" && run.queue_position
              ? `Waiting for a free spot (number ${run.queue_position} in line)`
              : run.progress}
            {busy && "…"}
          </p>
          {run.failed && (
            <p className="text-xs text-comp-text-faint">Press Play to try again. If it keeps failing, tell your teacher.</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {run.state === "running" && (
            <>
              <span className="inline-flex items-center gap-1 font-comp-mono text-sm" title="Time left">
                <Clock className="h-4 w-4 text-comp-text-faint" aria-hidden /> {clock(secondsLeft)}
              </span>
              <Link
                href={`/practice/runs/${run.id}/console`}
                target="_blank"
                className="inline-flex items-center gap-1 rounded-sm border border-comp-line-strong px-3 py-1.5 text-sm font-semibold hover:bg-comp-panel-alt"
              >
                <Monitor className="h-4 w-4" aria-hidden /> Open Kali
              </Link>
              {run.can_extend && (
                <button
                  type="button"
                  onClick={() => void act("extend")}
                  className="rounded-sm border border-comp-line px-3 py-1.5 text-sm hover:border-comp-line-strong"
                >
                  +30 min
                </button>
              )}
            </>
          )}
          {(run.state === "queued" || run.state === "starting" || run.state === "running") && (
            <button
              type="button"
              onClick={() => void act("stop")}
              className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-3 py-1.5 text-sm hover:border-comp-line-strong"
            >
              <Square className="h-3.5 w-3.5" aria-hidden /> Stop
            </button>
          )}
        </div>
      </PanelBody>
    </Panel>
  );
}
