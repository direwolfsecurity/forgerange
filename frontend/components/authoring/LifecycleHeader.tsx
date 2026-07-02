// frontend/components/authoring/LifecycleHeader.tsx

"use client";

import { useState } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import { experiencesApi } from "@/lib/api/experiences";

import type {
  AuthoringLifecycle,
  LifecycleView,
} from "@/lib/authoring/types";

import { DisabledReasons } from "@/components/authoring";

const ORDER: LifecycleView[] = [
  "draft",
  "measurable",
  "publishable",
  "operational",
];

function label(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function lifecycleBadgeClass(view: AuthoringLifecycle["current"]) {
  if (view === "draft") {
    return "border-slate-500/40 bg-slate-500/20 text-slate-300";
  }

  if (view === "measurable") {
    return "border-sky-500/40 bg-sky-500/20 text-sky-300";
  }

  if (view === "publishable") {
    return "border-violet-500/40 bg-violet-500/20 text-violet-300";
  }

  if (view === "operational") {
    return "border-green-500/40 bg-green-500/20 text-green-300";
  }

  return "border-zinc-500/40 bg-zinc-500/20 text-zinc-400";
}

function lifecycleButtonClass({
  view,
  isActive,
  isCurrent,
}: {
  view: LifecycleView;
  isActive: boolean;
  isCurrent: boolean;
}) {
  const base = "border transition-colors";

  if (isActive) {
    if (view === "draft") {
      return `${base} border-slate-400/50 bg-slate-500/20 text-slate-100 hover:bg-slate-500/25`;
    }

    if (view === "measurable") {
      return `${base} border-sky-400/50 bg-sky-500/25 text-sky-100 hover:bg-sky-500/30`;
    }

    if (view === "publishable") {
      return `${base} border-violet-400/50 bg-violet-500/25 text-violet-100 hover:bg-violet-500/30`;
    }

    return `${base} border-green-400/50 bg-green-500/25 text-green-100 hover:bg-green-500/30`;
  }

  if (isCurrent) {
    return `${base} ${lifecycleBadgeClass(view)} hover:brightness-110`;
  }

  return `${base} border-slate-700 bg-transparent text-slate-300 hover:bg-slate-800/60`;
}

function formatTransitionError(message: string) {
  const cleaned = message.replace("API error 422: ", "");

  try {
    const parsed = JSON.parse(cleaned) as {
      from_state?: string;
      to_state?: string;
    };

    const from = parsed.from_state
      ? label(parsed.from_state)
      : "current state";

    const to = parsed.to_state
      ? label(parsed.to_state)
      : "requested state";

    return `Transition blocked: cannot enter ${to} from ${from}. Server validation reports this lifecycle state is not currently allowed.`;
  } catch {
    return message.replace("API error 422: ", "Transition blocked: ");
  }
}

interface LifecycleHeaderProps {
  experienceId: string;
  lifecycle: AuthoringLifecycle;
  activeView: LifecycleView;
  onChangeView: (view: LifecycleView) => void;
  onRefresh?: () => Promise<void>;
}

export function LifecycleHeader({
  experienceId,
  lifecycle,
  activeView,
  onChangeView,
  onRefresh,
}: LifecycleHeaderProps) {
  const [transitioningTo, setTransitioningTo] =
    useState<LifecycleView | null>(null);

  const [transitionError, setTransitionError] =
    useState<string | null>(null);

  async function requestTransition(view: LifecycleView) {
    const transition = lifecycle.can_transition_to?.[view];
    const allowed = transition?.allowed ?? false;

    if (!allowed) return;

    setTransitionError(null);
    setTransitioningTo(view);

    try {
      await experiencesApi.transitionLifecycle(experienceId, {
        to_state: view,
        expected_from_state: lifecycle.current,
        include_validation: true,
        reason: `Transition requested from authoring lifecycle UI to ${view}`,
      });

      if (onRefresh) {
        await onRefresh();
      }
    } catch (error) {
      const message =
        error instanceof Error
          ? formatTransitionError(error.message)
          : "Lifecycle transition failed";

      setTransitionError(message);
    } finally {
      setTransitioningTo(null);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-4">
        <div className="flex flex-row items-center justify-between gap-4">
          <div>
            <CardTitle>Lifecycle</CardTitle>

            <div className="mt-1 text-sm text-muted-foreground">
              Current:&nbsp;
              <Badge
                variant="outline"
                className={lifecycleBadgeClass(lifecycle.current)}
              >
                {label(lifecycle.current)}
              </Badge>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          {ORDER.map((view) => {
            const isActive = activeView === view;
            const isCurrent = lifecycle.current === view;

            const transition = lifecycle.can_transition_to?.[view];
            const canEnter = transition?.allowed ?? false;
            const reasons = transition?.reasons ?? [];

            return (
              <div key={view} className="flex min-w-40 flex-col gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  className={lifecycleButtonClass({
                    view,
                    isActive,
                    isCurrent,
                  })}
                  onClick={() => onChangeView(view)}
                >
                  {label(view)}
                  {isCurrent ? (
                    <span className="ml-2 text-xs opacity-80">
                      current
                    </span>
                  ) : null}
                </Button>

                {!isCurrent ? (
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!canEnter || transitioningTo !== null}
                    onClick={() => void requestTransition(view)}
                  >
                    {transitioningTo === view
                      ? "Transitioning…"
                      : `Move to ${label(view)}`}
                  </Button>
                ) : null}

                {!canEnter && reasons.length > 0 ? (
                  <DisabledReasons reasons={reasons} />
                ) : null}
              </div>
            );
          })}
        </div>

        {transitionError ? (
          <div className="rounded-md border border-red-500/20 bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {transitionError}
          </div>
        ) : null}
      </CardHeader>

      <CardContent className="text-sm text-muted-foreground">
        Lifecycle views are read-only perspectives. Lifecycle transitions are
        requested here, validated server-side, and recorded by the backend.
      </CardContent>
    </Card>
  );
}