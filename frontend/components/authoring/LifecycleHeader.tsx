// frontend/components/authoring/LifecycleHeader.tsx

"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import type {
  AuthoringLifecycle,
  LifecycleView,
} from "@/lib/authoring/types";

import { DisabledReasons } from "@/components/authoring";

/* ============================================================
 * Constants
 * ============================================================ */

const ORDER: LifecycleView[] = [
  "draft",
  "measurable",
  "publishable",
  "operational",
];

function label(s: string) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/* ============================================================
 * Component
 * ============================================================ */

interface LifecycleHeaderProps {
  lifecycle: AuthoringLifecycle;

  /** Which lifecycle view the UI is currently showing */
  activeView: LifecycleView;

  /** Pure UI state change — must not mutate backend state */
  onChangeView: (view: LifecycleView) => void;
}

export function LifecycleHeader({
  lifecycle,
  activeView,
  onChangeView,
}: LifecycleHeaderProps) {
  return (
    <Card>
      <CardHeader className="flex flex-col gap-4">
        {/* --------------------------------------------------
         * Header / Current State
         * -------------------------------------------------- */}
        <div className="flex flex-row items-center justify-between gap-4">
          <div>
            <CardTitle>Lifecycle</CardTitle>
            <div className="mt-1 text-sm text-muted-foreground">
              Current:&nbsp;
              <Badge variant="secondary" className="align-middle">
                {label(lifecycle.current)}
              </Badge>
            </div>
          </div>
        </div>

        {/* --------------------------------------------------
         * Lifecycle View Tabs (NOT transitions)
         * -------------------------------------------------- */}
        <div className="flex flex-wrap gap-2">
          {ORDER.map((view) => {
            const isActive = activeView === view;
            const isCurrent = lifecycle.current === view;

            const transition = lifecycle.can_transition_to?.[view];
            const canEnter = transition?.allowed ?? false;
            const reasons = transition?.reasons ?? [];

            return (
              <div key={view} className="flex flex-col gap-1">
                <Button
                  size="sm"
                  variant={isActive ? "default" : "secondary"}
                  onClick={() => onChangeView(view)}
                >
                  {label(view)}
                  {isCurrent && (
                    <span className="ml-2 text-xs opacity-70">(current)</span>
                  )}
                </Button>

                {/* Explainability only — never blocks navigation */}
                {!canEnter && reasons.length > 0 ? (
                  <DisabledReasons reasons={reasons} />
                ) : null}
              </div>
            );
          })}
        </div>
      </CardHeader>

      <CardContent className="text-sm text-muted-foreground">
        Lifecycle views are read-only perspectives. Validation and transitions
        are computed server-side; this UI only renders them.
      </CardContent>
    </Card>
  );
}
