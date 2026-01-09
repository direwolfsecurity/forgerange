"use client";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

import type { AuthoringLifecycle } from "@/lib/authoring";
import { DisabledReasons } from "@/components/authoring";


const ORDER: AuthoringLifecycle["current"][] = [
  "draft",
  "measurable",
  "publishable",
  "operational",
];

function label(s: string) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function LifecycleHeader({ lifecycle }: { lifecycle: AuthoringLifecycle }) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-4">
        <div>
          <CardTitle>Lifecycle</CardTitle>
          <div className="mt-1 text-sm text-muted-foreground">
            Current:{" "}
            <Badge variant="secondary" className="align-middle">
              {label(lifecycle.current)}
            </Badge>
          </div>
        </div>

        {/* Step 5 will wire these to mutation endpoints.
            For Step 4, buttons are present + disabled/enabled from policy only. */}
        <div className="flex flex-wrap gap-2">
          {ORDER.filter((s) => s !== lifecycle.current).map((target) => {
            const t = lifecycle.can_transition_to[target];
            const allowed = !!t?.allowed;
            const reasons = t?.reasons ?? [];

            return (
              <div key={target} className="flex flex-col items-end gap-1">
                <Button
                  size="sm"
                  disabled={!allowed}
                  onClick={() => {
                    // Step 5: POST transition, then refetch policy.
                    // For now: no-op (render-only).
                  }}
                >
                  Transition → {label(target)}
                </Button>

                {!allowed ? <DisabledReasons reasons={reasons} /> : null}
              </div>
            );
          })}
        </div>
      </CardHeader>

      <CardContent className="text-sm text-muted-foreground">
        Lifecycle affordances are computed server-side. This UI only renders them.
      </CardContent>
    </Card>
  );
}
