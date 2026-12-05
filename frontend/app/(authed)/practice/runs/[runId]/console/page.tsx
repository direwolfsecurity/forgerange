"use client";

// The Kali screen of a running lab, in its own tab: an RFB canvas pointed at
// our own WebSocket relay (app/routes/practice.py console), never at Proxmox.
// The top bar keeps the clock, +30 min and Stop in reach.

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import RFB from "@novnc/novnc";

import { api } from "@/lib/api";
import { practiceConsolePath } from "@/lib/api/practice";
import { buildConsoleWsUrl } from "@/lib/api/sessions";
import { clock, useRun } from "@/components/practice/useRun";

type Screen = "waiting" | "connecting" | "connected" | "disconnected";

export default function PracticeConsolePage() {
  const runId = useParams().runId as string;
  const { run, setRun, secondsLeft } = useRun(runId);
  const containerRef = useRef<HTMLDivElement>(null);
  const rfbRef = useRef<RFB | null>(null);
  const [screen, setScreen] = useState<Screen>("waiting");
  const [attempt, setAttempt] = useState(0);
  const running = run?.state === "running";

  useEffect(() => {
    if (!running || !containerRef.current) return;
    let cancelled = false;
    setScreen("connecting");
    const rfb = new RFB(containerRef.current, buildConsoleWsUrl(practiceConsolePath(runId)), {
      wsProtocols: ["binary"],
    });
    rfb.scaleViewport = true;
    rfb.addEventListener("connect", () => !cancelled && setScreen("connected"));
    rfb.addEventListener("disconnect", () => !cancelled && setScreen("disconnected"));
    rfbRef.current = rfb;
    return () => {
      cancelled = true;
      rfb.disconnect();
      rfbRef.current = null;
    };
  }, [running, runId, attempt]);

  async function stop() {
    setRun(await api.stopPracticeRun(runId));
  }
  async function extend() {
    setRun(await api.extendPracticeRun(runId));
  }

  return (
    <div className="flex h-screen w-screen flex-col bg-comp-base">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-comp-line px-4 py-2 text-sm">
        <span className="font-semibold">
          {run?.title ?? "Lab"} <span className="font-normal text-comp-text-dim">· Kali</span>
        </span>
        <div className="flex items-center gap-2">
          {running && <span className="font-comp-mono" title="Time left">{clock(secondsLeft)}</span>}
          {running && screen === "disconnected" && (
            <button type="button" onClick={() => setAttempt((n) => n + 1)} className="rounded-sm border border-comp-line px-2 py-1">
              Reconnect
            </button>
          )}
          {running && run?.can_extend && (
            <button type="button" onClick={() => void extend()} className="rounded-sm border border-comp-line px-2 py-1">
              +30 min
            </button>
          )}
          {running && (
            <button type="button" onClick={() => void stop()} className="rounded-sm border border-comp-line px-2 py-1">
              Stop lab
            </button>
          )}
        </div>
      </div>
      {!running && (
        <p className="p-6 text-sm text-comp-text-dim">
          {run ? (run.state === "stopped" || run.state === "error" ? "This lab is over. You can close this tab." : `${run.progress}…`) : "Loading…"}
        </p>
      )}
      <div ref={containerRef} className="min-h-0 flex-1" />
    </div>
  );
}
