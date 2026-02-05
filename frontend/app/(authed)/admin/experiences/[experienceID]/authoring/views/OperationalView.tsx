"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AuthoringPolicy } from "@/lib/authoring/types";

interface OperationalViewProps {
  policy: AuthoringPolicy;
}

export function OperationalView({ policy }: OperationalViewProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Operational Inspection</CardTitle>
      </CardHeader>

      <CardContent className="text-sm text-muted-foreground space-y-3">
        <p>
          This view evaluates runtime safety, reset policies, and repeatability.
          Operational checks are read-only.
        </p>

        <p>
          No operational rules are currently enforced for this experience.
        </p>
      </CardContent>
    </Card>
  );
}
