// frontend/components/authoring/PublishableTab.tsx

"use client";

import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";

type ValidationResult = {
  can_enter: {
    publishable: boolean;
  };
  blocking: Array<{
    facet: string;
    reason?: string;
  }>;
  compatibility?: {
    sensors: Array<{
      sensor_id: string;
      sensor_key: string;
      sensor_type: string;
      targets: Array<{
        target_id: string;
        target_name: string;
        status: "compatible" | "incompatible";
        reason?: string;
      }>;
    }>;
  };
};

type TargetInstance = {
  id: string;
  target_name?: string;
  target_type?: string;
  state: string;
  hostname?: string;
  ip_address?: string;
  reset_policy: string;
  is_persistent: boolean;
};

export function PublishableTab({
  validation,
  targets,
}: {
  validation: ValidationResult;
  targets: TargetInstance[];
}) {
  return (
    <div className="space-y-6">
      <PublishableStatusCard validation={validation} />
      <TargetsListCard targets={targets} />
      <SensorCoverageCard compatibility={validation.compatibility} />
    </div>
  );
}
function PublishableStatusCard({
  validation,
}: {
  validation: {
    can_enter: { publishable: boolean };
    blocking: Array<{ facet: string; reason?: string }>;
  };
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Publishable Status</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {validation.can_enter.publishable ? (
          <p className="text-green-600">
            ✔ This experience is publishable.
          </p>
        ) : (
          <>
            <p className="text-red-600">
              ✖ This experience is not publishable.
            </p>
            <ul className="list-disc pl-5 text-muted-foreground">
              {validation.blocking.map((b, i) => (
                <li key={i}>
                  <strong>{b.facet}</strong>
                  {b.reason ? ` — ${b.reason}` : null}
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
function TargetsListCard({
  targets,
}: {
  targets: Array<{
    id: string;
    target_name?: string;
    target_type?: string;
    state: string;
    hostname?: string;
    ip_address?: string;
    reset_policy: string;
    is_persistent: boolean;
  }>;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Targets</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {targets.length === 0 ? (
          <p className="text-muted-foreground">
            No targets are associated with this experience.
          </p>
        ) : (
          <ul className="space-y-2">
            {targets.map((t) => (
              <li
                key={t.id}
                className="rounded border p-2"
              >
                <div className="font-medium">
                  {t.target_name ?? "Unnamed Target"}
                </div>
                <div className="text-muted-foreground">
                  {t.target_type} • {t.state}
                </div>
                <div className="text-xs text-muted-foreground">
                  Reset policy: {t.reset_policy}
                  {t.is_persistent ? " (persistent)" : ""}
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
function SensorCoverageCard({
  compatibility,
}: {
  compatibility?: {
    sensors: Array<{
      sensor_id: string;
      sensor_key: string;
      sensor_type: string;
      targets: Array<{
        target_id: string;
        target_name: string;
        status: "compatible" | "incompatible";
        reason?: string;
      }>;
    }>;
  };
}) {
  if (!compatibility) {
    return null;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sensor Coverage</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {compatibility.sensors.map((s) => (
          <div key={s.sensor_id}>
            <div className="font-medium">
              {s.sensor_key} ({s.sensor_type})
            </div>
            <ul className="ml-4 list-disc">
              {s.targets.map((t) => (
                <li
                  key={t.target_id}
                  className={
                    t.status === "compatible"
                      ? "text-green-600"
                      : "text-red-600"
                  }
                >
                  {t.target_name}
                  {t.reason ? ` — ${t.reason}` : ""}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
