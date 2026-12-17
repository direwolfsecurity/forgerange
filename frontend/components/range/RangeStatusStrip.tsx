"use client";

// A thin strip that shows whether the range's shared services are up:
// the grey internet (DNS, mirror, CA, time...), ForgeRange and the checker.
// It reads the checker's public list through ForgeRange, so students see
// it too. Red cell services are never in that list.
//
// Design rules: cyan = up, amber = partly up, red = down. No green.

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { PublicStatus } from "@/lib/api/checker";

const EVERY_MS = 60_000;

function tone(state: string): string {
  if (state === "up") return "border-comp-telemetry/60 text-comp-telemetry";
  if (state === "degraded") return "border-comp-signal/60 text-comp-signal";
  if (state === "down") return "border-destructive/60 text-destructive";
  return "border-comp-line text-comp-text-faint";
}

function since(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function RangeStatusStrip() {
  const [data, setData] = useState<PublicStatus | null>(null);

  useEffect(() => {
    let stop = false;
    async function load() {
      try {
        const answer = await api.getRangePublic();
        if (!stop) setData(answer);
      } catch {
        // A failed read just leaves the last answer on screen.
      }
    }
    void load();
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, []);

  // No checker set up: show nothing rather than a scary empty box.
  if (!data || !data.configured) return null;

  const down = data.services.filter((s) => s.state === "down" || s.state === "degraded");
  return (
    <div className="rounded-md border border-comp-line px-3 py-2 text-sm space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-semibold">
          Range status:{" "}
          {data.error ? (
            <span className="text-comp-text-faint">checker not answering</span>
          ) : down.length === 0 ? (
            <span className="text-comp-telemetry">everything is up</span>
          ) : (
            <span className="text-comp-signal">
              {down.length} {down.length === 1 ? "service has" : "services have"} a problem
            </span>
          )}
        </span>
        {data.now && <span className="text-xs text-comp-text-faint">checked {since(data.now)}</span>}
      </div>
      <div className="flex flex-wrap gap-1">
        {data.services.map((s) => (
          <span
            key={s.service}
            className={`rounded border px-2 py-0.5 font-comp-mono text-xs ${tone(s.state)}`}
            title={s.changed_at ? `${s.state} since ${since(s.changed_at)}` : s.state}
          >
            {s.title || s.service}
          </span>
        ))}
      </div>
    </div>
  );
}
