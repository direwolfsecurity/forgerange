"use client";

// The Kali screen of a running lab, in its own tab: an RFB canvas pointed at
// our own WebSocket relay (app/routes/practice.py console), never at Proxmox.
// First we ask the backend for a console: a one-time socket path and the VNC
// password the Proxmox console asks for once the socket is open.
// The top bar keeps the clock, +30 min and Stop in reach, and says what the
// connection is doing, so a blank screen always has a reason next to it.

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import RFB from "@novnc/novnc";

import { api } from "@/lib/api";
import { buildConsoleWsUrl } from "@/lib/api/sessions";
import { clock, useRun } from "@/components/practice/useRun";

type Screen = "waiting" | "connecting" | "connected" | "disconnected";

const SCREEN_TEXT: Record<Screen, string> = {
  waiting: "",
  connecting: "Connecting…",
  connected: "Connected",
  disconnected: "Not connected",
};

export default function PracticeConsolePage() {
  const runId = useParams().runId as string;
  const { run, setRun, secondsLeft } = useRun(runId);
  const containerRef = useRef<HTMLDivElement>(null);
  const rfbRef = useRef<RFB | null>(null);
  const [screen, setScreen] = useState<Screen>("waiting");
  const [attempt, setAttempt] = useState(0);
  const [problem, setProblem] = useState<string | null>(null);
  const running = run?.state === "running";

  useEffect(() => {
    if (!running || !containerRef.current) return;
    const container = containerRef.current;
    let cancelled = false;
    let rfb: RFB | null = null;
    setScreen("connecting");
    setProblem(null);

    async function connect() {
      let ticket;
      try {
        ticket = await api.openPracticeConsole(runId);
      } catch (err) {
        if (cancelled) return;
        setScreen("disconnected");
        setProblem(err instanceof Error ? err.message : "Could not open the console.");
        return;
      }
      if (cancelled) return;
      const password = ticket.password;
      rfb = new RFB(container, buildConsoleWsUrl(ticket.ws_path), {
        wsProtocols: ["binary"],
        credentials: { password },
      });
      rfb.scaleViewport = true;
      rfb.addEventListener("connect", () => {
        if (cancelled) return;
        setScreen("connected");
        setProblem(null);
        rfb?.focus();
      });
      // The console asks for its password; answer it again if it asks twice.
      rfb.addEventListener("credentialsrequired", () => rfb?.sendCredentials({ password }));
      rfb.addEventListener("securityfailure", (e) => {
        if (cancelled) return;
        const reason = (e as CustomEvent<{ reason?: string }>).detail?.reason;
        setProblem(`The console refused the login${reason ? `: ${reason}` : ""}.`);
      });
      rfb.addEventListener("disconnect", (e) => {
        if (cancelled) return;
        setScreen("disconnected");
        const clean = (e as CustomEvent<{ clean?: boolean }>).detail?.clean;
        if (clean === false) setProblem((p) => p ?? "The connection to the console dropped.");
      });
      rfbRef.current = rfb;
    }

    void connect();
    return () => {
      cancelled = true;
      rfb?.disconnect();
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
          {running && screen !== "waiting" && (
            <span className="text-comp-text-dim" role="status">
              {SCREEN_TEXT[screen]}
              {problem ? ` · ${problem}` : ""}
            </span>
          )}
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
