"use client";

// The Kali screen of a running lab: an RFB (noVNC) canvas pointed at our own
// WebSocket relay (app/routes/practice.py console), never at Proxmox. First
// it asks the backend for a console: a one-time socket path and the VNC
// password the Proxmox console asks for once the socket is open.
//
// Used inside the lab page (next to the tasks) and alone in the pop-out
// window (/practice/runs/[runId]/console). A thin strip says what the
// connection is doing, so a blank screen always has a reason next to it.

import { useEffect, useRef, useState } from "react";
import RFB from "@novnc/novnc";

import { api } from "@/lib/api";
import { buildConsoleWsUrl } from "@/lib/api/sessions";
import { cn } from "@/lib/utils";

type Screen = "connecting" | "connected" | "disconnected";

const SCREEN_TEXT: Record<Screen, string> = {
  connecting: "Connecting to Kali…",
  connected: "Kali",
  disconnected: "Not connected",
};

export function KaliConsole({
  runId,
  running,
  actions,
  className,
  open,
}: {
  runId: string;
  /** How to ask for a console. Default: the student's own (api.openPracticeConsole). */
  open?: (runId: string) => Promise<{ ws_path: string; password: string }>;
  /** Only connect while the lab runs. */
  running: boolean;
  /** Extra buttons for the strip (Pop out, Bring back…). */
  actions?: React.ReactNode;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const rfbRef = useRef<RFB | null>(null);
  const [screen, setScreen] = useState<Screen>("connecting");
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const openRef = useRef(open);
  useEffect(() => {
    openRef.current = open;
  }, [open]);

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
        ticket = await (openRef.current ?? api.openPracticeConsole)(runId);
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

  return (
    <div className={cn("flex min-h-0 flex-col bg-black", className)}>
      <div className="flex items-center justify-between gap-2 border-b border-comp-line bg-comp-base px-3 py-1 text-xs">
        <span className={cn("truncate", screen === "connected" ? "text-comp-text-dim" : "text-comp-text")} role="status">
          {SCREEN_TEXT[screen]}
          {problem ? ` · ${problem}` : ""}
        </span>
        <span className="flex shrink-0 items-center gap-1">
          {running && screen === "disconnected" && (
            <StripButton onClick={() => setAttempt((n) => n + 1)}>Reconnect</StripButton>
          )}
          {running && screen === "connected" && (
            <StripButton onClick={() => rfbRef.current?.sendCtrlAltDel()} title="Send Ctrl+Alt+Del to Kali">
              Ctrl+Alt+Del
            </StripButton>
          )}
          {actions}
        </span>
      </div>
      <div ref={containerRef} className="min-h-0 flex-1" />
    </div>
  );
}

export function StripButton({
  children,
  onClick,
  title,
}: {
  children: React.ReactNode;
  onClick: () => void;
  title?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-2 py-0.5 hover:border-comp-line-strong"
    >
      {children}
    </button>
  );
}
