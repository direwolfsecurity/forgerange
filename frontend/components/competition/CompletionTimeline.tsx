// frontend/components/competition/CompletionTimeline.tsx
//
// The completion screen's hero element: a horizontal, time-proportional
// strip of session lifecycle markers (started -> first traffic -> first
// relevant traffic -> last activity -> marked_done). Marker x-position is
// proportional to elapsed time, not equally spaced like ActRail — the
// deltas between markers ARE the story (four-minutes-thinking vs
// four-minutes-flailing reads identically on a scoreboard; not here).
//
// Color: single hue (comp-telemetry) for every populated marker — this is
// evidence, not a verdict, so there is no good/bad palette here. Absent
// markers (e.g. no relevant-port traffic ever observed) render hollow/faint
// in the summary row rather than being hidden or guessed at a fake position.

import * as React from "react";
import { cn } from "@/lib/utils";
import type { TimelineMarker, TimelineMarkerType } from "@/lib/api/read/sessionCompletion";

const MARKER_LABEL: Record<TimelineMarkerType, string> = {
  started: "Started",
  first_traffic: "First traffic",
  first_relevant_traffic: "First relevant traffic",
  last_activity: "Last activity",
  marked_done: "Marked done",
};

const MARKER_ORDER: TimelineMarkerType[] = [
  "started",
  "first_traffic",
  "first_relevant_traffic",
  "last_activity",
  "marked_done",
];

type CompletionTimelineProps = {
  markers: TimelineMarker[];
  className?: string;
};

type PositionedMarker = {
  marker: TimelineMarker;
  atMs: number;
  percent: number;
};

function formatClock(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatDelta(ms: number): string {
  if (ms < 0) ms = 0;
  const totalSeconds = Math.round(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  if (minutes === 0) return `${seconds}s`;
  return `${minutes}m ${seconds}s`;
}

export function CompletionTimeline({ markers, className }: CompletionTimelineProps) {
  const [selected, setSelected] = React.useState<TimelineMarkerType | null>(null);

  const byType = new Map(markers.map((m) => [m.marker, m]));
  const started = byType.get("started");
  const markedDone = byType.get("marked_done");

  const hasRange = Boolean(started?.at && markedDone?.at);
  const rangeStartMs = started?.at ? new Date(started.at).getTime() : null;
  const rangeEndMs = markedDone?.at ? new Date(markedDone.at).getTime() : null;

  const positioned: PositionedMarker[] = [];
  if (hasRange && rangeStartMs !== null && rangeEndMs !== null && rangeEndMs > rangeStartMs) {
    for (const type of MARKER_ORDER) {
      const marker = byType.get(type);
      if (!marker?.at) continue;
      const atMs = new Date(marker.at).getTime();
      const percent = Math.min(
        100,
        Math.max(0, ((atMs - rangeStartMs) / (rangeEndMs - rangeStartMs)) * 100)
      );
      positioned.push({ marker, atMs, percent });
    }
  }

  const missing = MARKER_ORDER.filter((type) => !byType.get(type)?.at);

  return (
    <div className={cn("space-y-5", className)}>
      {!hasRange ? (
        <p className="font-comp-mono text-xs text-comp-text-faint">
          No timeline data available for this session yet.
        </p>
      ) : (
        <>
          {/* The proportional strip */}
          <div className="relative pt-2 pb-8" aria-label="Session timeline">
            <div
              className="absolute left-0 right-0 top-1/2 h-0.5 -translate-y-1/2 bg-comp-line-strong"
              aria-hidden="true"
            />
            {positioned.map((p, i) => {
              const prev = positioned[i - 1];
              const isSelected = selected === p.marker.marker;
              return (
                <React.Fragment key={p.marker.marker}>
                  {prev && (
                    <span
                      className="absolute top-0 -translate-x-1/2 font-comp-mono text-[10px] text-comp-text-faint whitespace-nowrap"
                      style={{ left: `${(prev.percent + p.percent) / 2}%` }}
                    >
                      +{formatDelta(p.atMs - prev.atMs)}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelected(isSelected ? null : p.marker.marker)}
                    className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2 flex flex-col items-center gap-2 group"
                    style={{ left: `${p.percent}%` }}
                    aria-expanded={isSelected}
                  >
                    <span
                      className={cn(
                        "h-2.5 w-2.5 rounded-full ring-2 ring-comp-base transition-transform",
                        "bg-comp-telemetry",
                        isSelected && "scale-125"
                      )}
                      aria-hidden="true"
                    />
                    <span
                      className={cn(
                        "font-comp-mono text-[10px] uppercase tracking-wide whitespace-nowrap",
                        isSelected ? "text-comp-telemetry" : "text-comp-text-dim"
                      )}
                    >
                      {MARKER_LABEL[p.marker.marker]}
                    </span>
                  </button>
                </React.Fragment>
              );
            })}
          </div>

          {selected && byType.get(selected)?.at && (
            <div className="rounded-sm border border-comp-line bg-comp-panel-alt px-4 py-3 font-comp-mono text-xs text-comp-text-dim">
              <div className="text-comp-text">{MARKER_LABEL[selected]}</div>
              <div className="mt-1">{formatClock(byType.get(selected)!.at!)}</div>
              {selected === "marked_done" && byType.get(selected)?.actor_type && (
                <div className="mt-1 text-comp-text-faint">
                  by {byType.get(selected)!.actor_type}
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* Summary row: every marker, including gaps — real partial state, not hidden */}
      <div className="grid grid-cols-2 gap-x-6 gap-y-1.5 sm:grid-cols-5">
        {MARKER_ORDER.map((type) => {
          const marker = byType.get(type);
          const present = Boolean(marker?.at);
          return (
            <div key={type} className="flex flex-col gap-0.5">
              <span className="font-comp-mono text-[10px] uppercase tracking-wide text-comp-text-faint">
                {MARKER_LABEL[type]}
              </span>
              <span
                className={cn(
                  "font-comp-mono text-xs",
                  present ? "text-comp-text-dim" : "text-comp-text-faint italic"
                )}
              >
                {present ? formatClock(marker!.at!) : "no data"}
              </span>
            </div>
          );
        })}
      </div>
      {missing.length > 0 && hasRange && (
        <p className="font-comp-mono text-[11px] text-comp-text-faint">
          {missing.length} of {MARKER_ORDER.length} markers have no data for this session.
        </p>
      )}
    </div>
  );
}
