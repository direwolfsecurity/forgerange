// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/views/OperationalView.tsx

"use client";

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import type { AuthoringPolicy } from "@/lib/authoring/types";

interface OperationalViewProps {
  policy: AuthoringPolicy;
}

export function OperationalView({
  policy,
}: OperationalViewProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Operational Inspection</CardTitle>
      </CardHeader>

      <CardContent className="space-y-3 text-sm text-muted-foreground">
        <p>
          This view evaluates runtime safety, reset policies,
          repeatability, and operational readiness.
        </p>

        <div className="rounded-md border p-3">
          <div className="text-xs uppercase tracking-wide">
            Lifecycle
          </div>

          <pre className="mt-2 overflow-auto text-xs">
            {JSON.stringify(policy.lifecycle, null, 2)}
          </pre>
        </div>

        <p>
          No operational rules are currently enforced for this
          experience.
        </p>
      </CardContent>
    </Card>
  );
}