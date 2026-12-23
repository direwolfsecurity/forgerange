"use client";

// The Kali screen of a running lab on its own (the lab page's Pop out opens
// this in a window). The top bar keeps the clock, +30 min and Stop in reach.

import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { KaliConsole } from "@/components/practice/KaliConsole";
import { StopLabButton } from "@/components/practice/StopLabButton";
import { clock, useRun } from "@/components/practice/useRun";

export default function PracticeConsolePage() {
  const runId = useParams().runId as string;
  const { run, setRun, secondsLeft } = useRun(runId);
  const running = run?.state === "running";

  async function extend() {
    setRun(await api.extendPracticeRun(runId));
  }

  return (
    <div className="fr-screen-h flex w-screen flex-col bg-comp-base">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-comp-line px-4 py-2 text-sm">
        <span className="font-semibold">
          {run?.title ?? "Lab"} <span className="font-normal text-comp-text-dim">· Kali</span>
        </span>
        <div className="flex items-center gap-2">
          {running && <span className="font-comp-mono" title="Time left">{clock(secondsLeft)}</span>}
          {running && run?.can_extend && (
            <button type="button" onClick={() => void extend()} className="rounded-sm border border-comp-line px-2 py-1">
              +30 min
            </button>
          )}
          {run && running && (
            <StopLabButton
              run={run}
              onChange={setRun}
              label="Stop lab"
              className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-2 py-1"
            />
          )}
        </div>
      </div>
      {!running && (
        <p className="p-6 text-sm text-comp-text-dim">
          {run ? (run.state === "stopped" || run.state === "error" ? "This lab is over. You can close this window." : `${run.progress}…`) : "Loading…"}
        </p>
      )}
      {running && <KaliConsole runId={runId} running className="flex-1" />}
    </div>
  );
}
