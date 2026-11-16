"use client";

// The thin start -> queue -> progress -> console surface. Deliberately
// light — real states (queued/starting/running/error/"already active"),
// no HUD. The rich play HUD (embedded console, controls, instructions,
// done button, timer) is next slice; this ends at a proven console link.

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";

import { api } from "@/lib/api";
import type { SessionStatus } from "@/lib/api/sessions";
import { Panel, PanelBody, SectionHead } from "@/components/competition";

const POLL_INTERVAL_MS = 2000;

export default function SessionPlayPage() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const experienceId = searchParams.get("experienceId") ?? undefined;
  const initialSessionId = searchParams.get("sessionId") ?? undefined;

  const [sessionId, setSessionId] = useState<string | undefined>(initialSessionId);
  const [status, setStatus] = useState<SessionStatus | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const pollOnce = useCallback(async (id: string) => {
    try {
      const s = await api.getSessionStatus(id);
      setStatus(s);
      if (s.state === "running" || s.state === "error" || s.state === "stopped") {
        stopPolling();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load session status");
      stopPolling();
    }
  }, [stopPolling]);

  useEffect(() => {
    if (!sessionId) return;

    void pollOnce(sessionId);
    pollRef.current = setInterval(() => void pollOnce(sessionId), POLL_INTERVAL_MS);

    return () => stopPolling();
  }, [sessionId, pollOnce, stopPolling]);

  async function handleStart() {
    if (!experienceId) return;
    setStarting(true);
    setError(null);

    try {
      const result = await api.startSession(experienceId);
      setSessionId(result.session_id);
      router.replace(`/sessions/play?sessionId=${result.session_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start session");
    } finally {
      setStarting(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6 px-6 py-10">
      <div>
        <span className="font-comp-mono text-xs uppercase tracking-[0.2em] text-comp-text-faint">
          Play
        </span>
        <h1 className="mt-2 font-comp-display text-3xl font-semibold text-comp-text">
          Session
        </h1>
      </div>

      <Panel>
        <PanelBody className="space-y-4">
          <SectionHead label="Status" />

          {error && (
            <p className="font-comp-mono text-xs text-comp-signal">{error}</p>
          )}

          {!sessionId && !error && (
            <div className="space-y-3">
              <p className="font-comp-mono text-xs text-comp-text-dim">
                {experienceId
                  ? "Press start to queue a new session."
                  : "No experience specified — pass ?experienceId=… to start one."}
              </p>
              <button
                type="button"
                disabled={!experienceId || starting}
                onClick={() => void handleStart()}
                className="rounded-sm border border-comp-signal px-4 py-2 font-comp-mono text-xs uppercase tracking-wide text-comp-signal disabled:opacity-40"
              >
                {starting ? "Starting…" : "Start session"}
              </button>
            </div>
          )}

          {status && status.state === "queued" && (
            <p className="font-comp-mono text-sm text-comp-text-dim">
              Queued — position <span className="text-comp-telemetry">{status.queue_position}</span>
            </p>
          )}

          {status && status.state === "starting" && (
            <div className="space-y-2">
              <p className="font-comp-mono text-xs text-comp-text-faint">Provisioning…</p>
              {(status.vm_progress ?? []).map((vm) => (
                <div key={vm.role} className="flex items-center justify-between font-comp-mono text-xs">
                  <span className="text-comp-text-dim">{vm.role}</span>
                  <span className="text-comp-telemetry">{vm.provision_state}</span>
                </div>
              ))}
            </div>
          )}

          {status && status.state === "running" && status.console && (
            <div className="space-y-2">
              <p className="font-comp-mono text-sm text-comp-hold">Running</p>
              <Link
                href={`/sessions/${status.session_id}/console`}
                className="inline-block rounded-sm border border-comp-hold px-4 py-2 font-comp-mono text-xs uppercase tracking-wide text-comp-hold"
              >
                Open console
              </Link>
            </div>
          )}

          {status && status.state === "error" && (
            <p className="font-comp-mono text-sm text-comp-signal">
              Session errored — please try starting again.
            </p>
          )}

          {status && status.state === "stopped" && (
            <p className="font-comp-mono text-sm text-comp-text-dim">Session ended.</p>
          )}
        </PanelBody>
      </Panel>
    </div>
  );
}
