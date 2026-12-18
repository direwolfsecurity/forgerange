"use client";

// The minimal proof the console link works: an RFB canvas filling the
// viewport, pointed at our own WebSocket relay (never Proxmox directly —
// see app/routes/console_proxy.py for why). No HUD chrome here on purpose
// (controls/instructions/input-capture/done/timer) — that's next slice.

import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import RFB from "@novnc/novnc";

import { api } from "@/lib/api";
import { buildConsoleWsUrl } from "@/lib/api/sessions";

type ConnectionState = "loading" | "connecting" | "connected" | "disconnected" | "error";

export default function SessionConsolePage() {
  const params = useParams();
  const sessionId =
    typeof params.sessionId === "string" ? params.sessionId : undefined;

  const containerRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<ConnectionState>("loading");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId || !containerRef.current) return;

    let rfb: RFB | null = null;
    let cancelled = false;

    async function connect() {
      try {
        const status = await api.getSessionStatus(sessionId!);
        if (cancelled) return;

        if (!status.console) {
          setState("error");
          setErrorMessage(`Session is '${status.state}', not running — no console available.`);
          return;
        }

        setState("connecting");
        const wsUrl = buildConsoleWsUrl(status.console.ws_path);

        rfb = new RFB(containerRef.current!, wsUrl, { wsProtocols: ["binary"] });
        rfb.addEventListener("connect", () => !cancelled && setState("connected"));
        rfb.addEventListener("disconnect", () => !cancelled && setState("disconnected"));
      } catch (err) {
        if (!cancelled) {
          setState("error");
          setErrorMessage(err instanceof Error ? err.message : "Failed to connect");
        }
      }
    }

    void connect();

    return () => {
      cancelled = true;
      rfb?.disconnect();
    };
  }, [sessionId]);

  return (
    <div className="fr-screen-h flex w-screen flex-col bg-comp-base">
      <div className="flex items-center justify-between border-b border-comp-line px-4 py-2 font-comp-mono text-xs uppercase tracking-wide text-comp-text-dim">
        <span>session console — {sessionId}</span>
        <span
          className={
            state === "connected"
              ? "text-comp-hold"
              : state === "error"
                ? "text-comp-signal"
                : "text-comp-text-faint"
          }
        >
          {state}
          {errorMessage ? `: ${errorMessage}` : ""}
        </span>
      </div>
      <div ref={containerRef} className="min-h-0 flex-1" />
    </div>
  );
}
