"use client";

// Follows the student's current lab run: polls fast while it is changing
// (queued, starting, stopping), slowly while it runs, and counts the clock
// down locally between polls.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { PracticeRun } from "@/lib/api/practice";

const FAST_MS = 3000;
const SLOW_MS = 30000;

export function useRun(runId?: string) {
  const [run, setRun] = useState<PracticeRun | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const next = runId ? await api.getPracticeRun(runId) : await api.getCurrentPracticeRun();
      setRun(next);
      setSecondsLeft(next?.seconds_left ?? null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check your lab");
    } finally {
      setLoaded(true);
    }
  }, [runId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const state = run?.state;
  useEffect(() => {
    if (!state || state === "stopped" || state === "error") return;
    const timer = setInterval(() => void refresh(), state === "running" ? SLOW_MS : FAST_MS);
    return () => clearInterval(timer);
  }, [state, refresh]);

  useEffect(() => {
    if (state !== "running") return;
    const tick = setInterval(() => setSecondsLeft((s) => (s === null ? null : Math.max(0, s - 1))), 1000);
    return () => clearInterval(tick);
  }, [state]);

  return { run, setRun, loaded, secondsLeft, error, refresh };
}

export function clock(seconds: number | null): string {
  if (seconds === null) return "";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}
