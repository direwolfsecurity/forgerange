// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/views/PublishableView.tsx

"use client";

import { Badge } from "@/components/ui/badge";

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import type { TargetInstance } from "@/lib/api/targetInstances";

interface PublishableViewProps {
  targets: TargetInstance[];
}

function targetStateBadge(state: string) {
  if (state === "running") {
    return (
      <Badge
        variant="outline"
        className="border-green-500/40 bg-green-500/15 text-green-300"
      >
        running
      </Badge>
    );
  }

  if (state === "provisioning") {
    return (
      <Badge
        variant="outline"
        className="border-sky-500/40 bg-sky-500/15 text-sky-300"
      >
        provisioning
      </Badge>
    );
  }

  if (state === "pending") {
    return (
      <Badge
        variant="outline"
        className="border-amber-500/40 bg-amber-500/15 text-amber-300"
      >
        pending
      </Badge>
    );
  }

  return (
    <Badge
      variant="outline"
      className="border-red-500/40 bg-red-500/15 text-red-300"
    >
      {state}
    </Badge>
  );
}

export function PublishableView({
  targets,
}: PublishableViewProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Targets (Inspection)</CardTitle>
      </CardHeader>

      <CardContent className="space-y-4 text-sm">
        <p className="text-muted-foreground">
          Targets define the systems this experience can be deployed
          against. Target readiness affects publishability.
        </p>

        {targets.length === 0 ? (
          <div className="rounded-md border border-red-500/20 bg-red-500/10 px-3 py-2 text-red-300">
            No targets are attached to this experience.
          </div>
        ) : (
          <ul className="space-y-2">
            {targets.map((target) => {
              const metadata =
                target.metadata_json as
                  | Record<string, unknown>
                  | null
                  | undefined;

              const targetName =
                typeof metadata?.target_name === "string"
                  ? metadata.target_name
                  : "Unnamed target";

              return (
                <li
                  key={target.id}
                  className="flex items-center justify-between rounded-md border border-slate-800 bg-slate-950/40 px-3 py-3"
                >
                  <div className="space-y-1">
                    <div className="font-medium">
                      {targetName}
                    </div>

                    <div className="text-xs text-muted-foreground">
                      Instance ID: {target.id}
                    </div>

                    <div className="text-xs text-muted-foreground">
                      Persistent:{" "}
                      {target.is_persistent ? "Yes" : "No"}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {targetStateBadge(target.state)}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}