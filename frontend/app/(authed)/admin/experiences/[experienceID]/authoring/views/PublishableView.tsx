"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface PublishableViewProps {
  targets: any[];
}

export function PublishableView({ targets }: PublishableViewProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Targets (Inspection)</CardTitle>
      </CardHeader>

      <CardContent className="text-sm space-y-3">
        <p className="text-muted-foreground">
          Targets define the instruments this experience can be deployed against.
          Target readiness affects publishability.
        </p>

        {targets.length === 0 ? (
          <div className="text-destructive">
            No targets are attached to this experience.
          </div>
        ) : (
          <ul className="space-y-2">
            {targets.map((ti) => (
              <li
                key={ti.id}
                className="flex items-center justify-between rounded border px-3 py-2"
              >
                <div>
                  <div className="font-medium">
                    {ti.target?.name ?? "Unnamed target"}
                  </div>

                  <div className="text-xs text-muted-foreground">
                    Instance ID: {ti.id}
                  </div>
                </div>

                <Badge variant="secondary">attached</Badge>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
