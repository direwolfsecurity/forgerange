// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/views/MeasurableView.tsx

"use client";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

import { StatusBadge } from "@/components/authoring/StatusBadge";

import type { FacetPolicy } from "@/lib/authoring/types";
import type { SensorsForExperienceResponse } from "@/lib/api/sensors";

interface MeasurableViewProps {
  sensorsFacet: FacetPolicy | null;
  sensors: SensorsForExperienceResponse | null;
}

export function MeasurableView({
  sensorsFacet,
  sensors,
}: MeasurableViewProps) {
  const boundSensors = sensors?.sensors ?? [];

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sensors (Inspection)</CardTitle>
      </CardHeader>

      <CardContent className="space-y-4 text-sm">
        {!sensorsFacet ? (
          <p className="text-muted-foreground">
            No sensor policy available.
          </p>
        ) : (
          <>
            <div className="flex items-center gap-2">
              <span className="font-medium">Status:</span>
              <StatusBadge status={sensorsFacet.status} />
            </div>

            <p className="text-muted-foreground">
              Sensors determine whether evidence can be generated for the
              declared dimensions. Sensor readiness affects measurability,
              not deployability.
            </p>

            {sensorsFacet.editor?.reasons?.length > 0 ? (
              <div className="space-y-1">
                <div className="font-medium">Notes</div>

                <ul className="list-disc pl-5 text-muted-foreground">
                  {sensorsFacet.editor.reasons.map((reason, index) => (
                    <li key={`${reason.message}-${index}`}>
                      {reason.message}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            <div className="border-t pt-3" />

            <div className="space-y-2">
              <div className="font-medium">Bound Sensors</div>

              {boundSensors.length === 0 ? (
                <p className="text-muted-foreground">
                  No sensors are currently bound to this experience.
                </p>
              ) : (
                <ul className="space-y-2">
                  {boundSensors.map((sensor) => (
                    <li
                      key={sensor.id}
                      className="space-y-1 rounded border px-3 py-2"
                    >
                      <div className="flex items-center justify-between gap-4">
                        <div className="font-medium">
                          {sensor.display_name}
                        </div>

                        <Badge
                          variant="outline"
                          className="border-slate-600 bg-slate-900/40 text-slate-300"
                        >
                          {sensor.type}
                        </Badge>
                      </div>

                      <div className="text-xs text-muted-foreground">
                        Key: {sensor.key}
                        {sensor.version ? ` · v${sensor.version}` : null}
                      </div>

                      <div className="text-xs text-muted-foreground">
                        Dimensions:
                        {sensor.dimensions.length === 0 ? (
                          " none"
                        ) : (
                          <ul className="list-disc pl-5">
                            {sensor.dimensions.map((dimension) => (
                              <li key={dimension.dimension_key}>
                                {dimension.dimension_key} · role=
                                {dimension.role} · ceiling=
                                {dimension.confidence_ceiling}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}