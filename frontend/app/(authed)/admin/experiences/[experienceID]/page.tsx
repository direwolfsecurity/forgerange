"use client";

import { use, useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { useAppShell } from "@/components/shell/AppShellContext";
import { Button } from "@/components/ui/button";

import {
  experiencesApi,
  type ExperienceLifecycleOut,
  type ExperienceOut,
} from "@/lib/api/experiences";
import { readExperiencesApi } from "@/lib/api/read/experiences";
import {
  targetInstancesApi,
  type TargetInstance,
} from "@/lib/api/targetInstances";
import {
  sensorsApi,
  type SensorForExperience,
} from "@/lib/api/sensors";
import { anchorsApi } from "@/lib/api/anchors";
import type { AnchorAuthoringOut } from "@/lib/api/types/anchorsAuthoring";

type PageProps = {
  params: Promise<{
    experienceID: string;
  }>;
};

export default function ExperienceDetailPage({ params }: PageProps) {
  const { experienceID } = use(params);

  const { capabilities } = useAppShell();
  const canRead = capabilities.includes("content:read");

  const [experience, setExperience] = useState<ExperienceOut | null>(null);
  const [lifecycle, setLifecycle] = useState<ExperienceLifecycleOut | null>(
    null
  );
  const [validation, setValidation] = useState<unknown | null>(null);
  const [targets, setTargets] = useState<TargetInstance[]>([]);
  const [sensors, setSensors] = useState<SensorForExperience[]>([]);
  const [anchors, setAnchors] = useState<AnchorAuthoringOut[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!canRead) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const [
        expResult,
        lifecycleResult,
        validationResult,
        targetResult,
        sensorResult,
        anchorResult,
      ] = await Promise.allSettled([
        experiencesApi.get(experienceID),
        experiencesApi.getLifecycle(experienceID),
        readExperiencesApi.getExperienceValidation(experienceID),
        targetInstancesApi.listTargetInstances({
          experience_id: experienceID,
        }),
        sensorsApi.getByExperience(experienceID),
        anchorsApi.listForExperience(experienceID),
      ]);

      if (expResult.status !== "fulfilled") {
        throw expResult.reason;
      }

      setExperience(expResult.value);

      setLifecycle(
        lifecycleResult.status === "fulfilled"
          ? lifecycleResult.value
          : null
      );

      setValidation(
        validationResult.status === "fulfilled"
          ? validationResult.value
          : null
      );

      setTargets(
        targetResult.status === "fulfilled"
          ? targetResult.value ?? []
          : []
      );

      setSensors(
        sensorResult.status === "fulfilled"
          ? sensorResult.value?.sensors ?? []
          : []
      );

      setAnchors(
        anchorResult.status === "fulfilled"
          ? anchorResult.value ?? []
          : []
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load experience"
      );
    } finally {
      setLoading(false);
    }
  }, [canRead, experienceID]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view this experience.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading experience…
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 space-y-4">
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>

        <Button asChild variant="outline" size="sm">
          <Link href="/admin/experiences">Back to experiences</Link>
        </Button>
      </div>
    );
  }

  if (!experience) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Experience not found.
      </div>
    );
  }

  const enabledAnchors = anchors.filter((anchor) => anchor.enabled).length;

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{experience.name}</h1>
          <p className="text-sm text-muted-foreground">
            Operational overview for this experience.
          </p>
        </div>

        <div className="flex gap-2">
          <Button asChild variant="outline" size="sm">
            <Link href="/admin/experiences">Back</Link>
          </Button>

          <Button asChild size="sm">
            <Link href={`/admin/experiences/${experience.id}/authoring`}>
              Author
            </Link>
          </Button>
        </div>
      </div>

      {experience.description && (
        <div className="rounded-md border p-4 text-sm">
          {experience.description}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-4">
        <SummaryCard
          label="Lifecycle"
          value={
            lifecycle?.current_state ??
            experience.lifecycle_state ??
            "draft"
          }
        />
        <SummaryCard label="Mode" value={experience.mode ?? "—"} />
        <SummaryCard label="Targets" value={String(targets.length)} />
        <SummaryCard label="Sensors" value={String(sensors.length)} />
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <section className="rounded-md border p-4 space-y-3">
          <h2 className="text-lg font-medium">Runtime Readiness</h2>

          <div className="grid gap-2 text-sm">
            <ReadinessRow label="Experience ID" value={experience.id} />
            <ReadinessRow label="Organization ID" value={experience.org_id} />
            <ReadinessRow
              label="Framework links"
              value={String(experience.frameworks?.length ?? 0)}
            />
            <ReadinessRow
              label="Anchors enabled"
              value={`${enabledAnchors} / ${anchors.length}`}
            />
          </div>
        </section>

        <section className="rounded-md border p-4 space-y-3">
          <h2 className="text-lg font-medium">Validation</h2>

          <pre className="max-h-64 overflow-auto rounded-md bg-muted p-3 text-xs">
            {validation
              ? JSON.stringify(validation, null, 2)
              : "No validation data available."}
          </pre>
        </section>
      </div>

      <TargetInstancesTable targets={targets} />
      <SensorsTable sensors={sensors} />
      <AnchorsTable anchors={anchors} />
    </div>
  );
}

function SummaryCard({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-md border p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-lg font-semibold">{value}</div>
    </div>
  );
}

function ReadinessRow({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <div className="flex justify-between gap-4 border-b pb-2 last:border-b-0">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-mono text-xs text-right">{value}</span>
    </div>
  );
}

function TargetInstancesTable({
  targets,
}: {
  targets: TargetInstance[];
}) {
  return (
    <section className="rounded-md border overflow-hidden">
      <div className="border-b p-4">
        <h2 className="text-lg font-medium">Target Instances</h2>
        <p className="text-sm text-muted-foreground">
          Real target systems associated with this experience.
        </p>
      </div>

      <table className="w-full text-sm">
        <thead className="bg-muted/40">
          <tr>
            <th className="px-3 py-2 text-left">ID</th>
            <th className="px-3 py-2 text-left">Template</th>
            <th className="px-3 py-2 text-left">State</th>
            <th className="px-3 py-2 text-left">Participant</th>
            <th className="px-3 py-2 text-left">Persistent</th>
          </tr>
        </thead>

        <tbody>
          {targets.map((target) => (
            <tr key={target.id} className="border-t">
              <td className="px-3 py-2 font-mono text-xs">
                {target.id}
              </td>
              <td className="px-3 py-2 font-mono text-xs">
                {target.target_template_id}
              </td>
              <td className="px-3 py-2">{target.state}</td>
              <td className="px-3 py-2 font-mono text-xs">
                {target.participant_id ?? "—"}
              </td>
              <td className="px-3 py-2">
                {target.is_persistent ? "Yes" : "No"}
              </td>
            </tr>
          ))}

          {targets.length === 0 && (
            <tr>
              <td
                colSpan={5}
                className="px-3 py-4 text-center text-muted-foreground"
              >
                No target instances found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  );
}

function SensorsTable({
  sensors,
}: {
  sensors: SensorForExperience[];
}) {
  return (
    <section className="rounded-md border overflow-hidden">
      <div className="border-b p-4">
        <h2 className="text-lg font-medium">Sensors</h2>
        <p className="text-sm text-muted-foreground">
          Trusted observers attached through the read model.
        </p>
      </div>

      <table className="w-full text-sm">
        <thead className="bg-muted/40">
          <tr>
            <th className="px-3 py-2 text-left">Key</th>
            <th className="px-3 py-2 text-left">Name</th>
            <th className="px-3 py-2 text-left">Type</th>
            <th className="px-3 py-2 text-left">Version</th>
            <th className="px-3 py-2 text-left">Dimensions</th>
          </tr>
        </thead>

        <tbody>
          {sensors.map((sensor) => (
            <tr key={sensor.id} className="border-t">
              <td className="px-3 py-2 font-mono text-xs">
                {sensor.key}
              </td>
              <td className="px-3 py-2">{sensor.display_name}</td>
              <td className="px-3 py-2">{sensor.type}</td>
              <td className="px-3 py-2">{sensor.version ?? "—"}</td>
              <td className="px-3 py-2">
                {sensor.dimensions?.length ?? 0}
              </td>
            </tr>
          ))}

          {sensors.length === 0 && (
            <tr>
              <td
                colSpan={5}
                className="px-3 py-4 text-center text-muted-foreground"
              >
                No sensors found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  );
}

function AnchorsTable({
  anchors,
}: {
  anchors: AnchorAuthoringOut[];
}) {
  return (
    <section className="rounded-md border overflow-hidden">
      <div className="border-b p-4">
        <h2 className="text-lg font-medium">Anchors</h2>
        <p className="text-sm text-muted-foreground">
          Authoring definitions only. Runtime awards should remain
          evidence-derived.
        </p>
      </div>

      <table className="w-full text-sm">
        <thead className="bg-muted/40">
          <tr>
            <th className="px-3 py-2 text-left">Key</th>
            <th className="px-3 py-2 text-left">Name</th>
            <th className="px-3 py-2 text-left">Enabled</th>
            <th className="px-3 py-2 text-left">Rules</th>
            <th className="px-3 py-2 text-left">Dimension</th>
          </tr>
        </thead>

        <tbody>
          {anchors.map((anchor) => (
            <tr key={anchor.id} className="border-t">
              <td className="px-3 py-2 font-mono text-xs">
                {anchor.key}
              </td>
              <td className="px-3 py-2">{anchor.name}</td>
              <td className="px-3 py-2">
                {anchor.enabled ? "Yes" : "No"}
              </td>
              <td className="px-3 py-2">
                {anchor.rules?.length ?? 0}
              </td>
              <td className="px-3 py-2 font-mono text-xs">
                {anchor.dimension_key ?? "—"}
              </td>
            </tr>
          ))}

          {anchors.length === 0 && (
            <tr>
              <td
                colSpan={5}
                className="px-3 py-4 text-center text-muted-foreground"
              >
                No anchors found.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  );
}