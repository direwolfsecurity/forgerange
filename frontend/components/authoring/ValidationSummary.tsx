// frontend/components/authoring/ValidationSummary.tsx

"use client";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { StatusBadge } from "@/components/authoring/StatusBadge";

type LifecycleGate = "measurable" | "publishable" | "operational";
type FacetStatus = "green" | "yellow" | "red";

type ValidationIssue = {
  facet?: string;
  dimension?: string;
  anchor_id?: string;
  sensor_id?: string;
  reason: string;
};

type CompatibilityTarget = {
  target_id: string;
  target_name: string;
  status: string;
  failed_layer?: string | null;
  reason: string;
};

type CompatibilitySensor = {
  sensor_id: string;
  sensor_key: string;
  sensor_type: string;
  has_any_compatible_target: boolean;
  targets: CompatibilityTarget[];
};

export type ExperienceValidationSummary = {
  experience_id: string;
  can_enter: Record<LifecycleGate, boolean>;
  blocking: ValidationIssue[];
  warnings: ValidationIssue[];
  facet_status: Record<string, FacetStatus>;
  compatibility?: {
    sensors: CompatibilitySensor[];
  };
  computed_at?: string;
};

interface ValidationSummaryProps {
  validation: ExperienceValidationSummary | null;
}

function gateLabel(gate: LifecycleGate) {
  if (gate === "measurable") return "Measurable";
  if (gate === "publishable") return "Publishable";
  return "Operational";
}

function gateBadge(allowed: boolean) {
  if (allowed) {
    return (
      <Badge
        variant="outline"
        className="border-green-500/40 bg-green-500/15 text-green-300"
      >
        ready
      </Badge>
    );
  }

  return (
    <Badge
      variant="outline"
      className="border-red-500/40 bg-red-500/15 text-red-300"
    >
      blocked
    </Badge>
  );
}

export function ValidationSummary({
  validation,
}: ValidationSummaryProps) {
  if (!validation) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Validation Summary</CardTitle>
        </CardHeader>

        <CardContent className="text-sm text-muted-foreground">
          No validation data available.
        </CardContent>
      </Card>
    );
  }

  const gates: LifecycleGate[] = [
    "measurable",
    "publishable",
    "operational",
  ];

  const facetEntries = Object.entries(validation.facet_status ?? {});

  return (
    <Card>
      <CardHeader>
        <CardTitle>Validation Summary</CardTitle>
      </CardHeader>

      <CardContent className="space-y-5 text-sm">
        <div className="grid gap-3 md:grid-cols-3">
          {gates.map((gate) => (
            <div key={gate} className="rounded-md border p-3">
              <div className="flex items-center justify-between gap-3">
                <div className="font-medium">{gateLabel(gate)}</div>
                {gateBadge(validation.can_enter?.[gate] ?? false)}
              </div>
            </div>
          ))}
        </div>

        {facetEntries.length > 0 ? (
          <div className="space-y-2">
            <div className="font-medium">Facet Health</div>

            <div className="flex flex-wrap gap-2">
              {facetEntries.map(([facet, status]) => (
                <div
                  key={facet}
                  className="flex items-center gap-2 rounded-md border px-3 py-2"
                >
                  <span className="capitalize text-muted-foreground">
                    {facet}
                  </span>
                  <StatusBadge status={status} />
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {validation.blocking.length > 0 ? (
          <div className="space-y-2">
            <div className="font-medium text-red-300">
              Blocking Issues
            </div>

            <ul className="space-y-2">
              {validation.blocking.map((issue, index) => (
                <li
                  key={`${issue.facet ?? "blocking"}-${issue.reason}-${index}`}
                  className="rounded-md border border-red-500/20 bg-red-500/10 px-3 py-2 text-red-200"
                >
                  <span className="font-medium capitalize">
                    {issue.facet ?? "unknown"}
                  </span>
                  : {issue.reason}
                  {issue.dimension ? (
                    <span className="text-red-200/70">
                      {" "}
                      · dimension={issue.dimension}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="rounded-md border border-green-500/20 bg-green-500/10 px-3 py-2 text-green-300">
            No blocking issues.
          </div>
        )}

        {validation.warnings.length > 0 ? (
          <div className="space-y-2">
            <div className="font-medium text-amber-300">
              Warnings
            </div>

            <ul className="space-y-2">
              {validation.warnings.map((issue, index) => (
                <li
                  key={`${issue.facet ?? "warning"}-${issue.reason}-${index}`}
                  className="rounded-md border border-amber-500/20 bg-amber-500/10 px-3 py-2 text-amber-200"
                >
                  <span className="font-medium capitalize">
                    {issue.facet ?? "unknown"}
                  </span>
                  : {issue.reason}
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {validation.computed_at ? (
          <div className="text-xs text-muted-foreground">
            Computed at {validation.computed_at}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}