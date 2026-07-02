// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/page.tsx

"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { experiencesApi } from "@/lib/api/experiences";
import { readExperiencesApi } from "@/lib/api/read/experiences";
import {
  targetInstancesApi,
  type TargetInstance,
} from "@/lib/api/targetInstances";
import {
  sensorsApi,
  type SensorsForExperienceResponse,
} from "@/lib/api/sensors";
import {
  dimensionsApi,
  type DimensionsForExperienceResponse,
} from "@/lib/api/dimensions";

import { adaptAuthoringPolicy } from "@/lib/authoring/adapters";
import type {
  AuthoringPolicy,
  LifecycleView,
} from "@/lib/authoring/types";
import type { ExperienceOut } from "@/lib/api/experiences";

import { LifecycleHeader } from "@/components/authoring";
import {
  ValidationSummary,
  type ExperienceValidationSummary,
} from "@/components/authoring/ValidationSummary";

import { DraftView } from "./views/DraftView";
import { MeasurableView } from "./views/MeasurableView";
import { PublishableView } from "./views/PublishableView";
import { OperationalView } from "./views/OperationalView";

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert";

export default function ExperienceAuthoringPage() {
  const params = useParams();
  const experienceIDParam = params.experienceID;

  if (typeof experienceIDParam !== "string") {
    throw new Error("ExperienceAuthoringPage loaded without experienceID");
  }

  const experienceID = experienceIDParam;

  const [policy, setPolicy] = useState<AuthoringPolicy | null>(null);
  const [experience, setExperience] = useState<ExperienceOut | null>(null);
  const [targets, setTargets] = useState<TargetInstance[]>([]);
  const [validation, setValidation] =
    useState<ExperienceValidationSummary | null>(null);

  const [sensors, setSensors] =
    useState<SensorsForExperienceResponse | null>(null);

  const [dimensions, setDimensions] =
    useState<DimensionsForExperienceResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [activeView, setActiveView] =
    useState<LifecycleView>("draft");

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);

    try {
      const [
        rawPolicy,
        exp,
        targetInstances,
        sensorsResult,
        dimensionsResult,
        validationResult,
      ] = await Promise.all([
        api.getAuthoringPolicy(experienceID),
        experiencesApi.get(experienceID),
        targetInstancesApi.listTargetInstances({
          experience_id: experienceID,
        }),
        sensorsApi.getByExperience(experienceID),
        dimensionsApi.getByExperience(experienceID),
        readExperiencesApi.getExperienceValidation(experienceID),
      ]);

      setPolicy(adaptAuthoringPolicy(rawPolicy));
      setExperience(exp);
      setTargets(targetInstances ?? []);
      setSensors(sensorsResult);
      setDimensions(dimensionsResult);
      setValidation(validationResult as ExperienceValidationSummary);
    } catch (error: unknown) {
      const message =
        error instanceof Error
          ? error.message
          : "Failed to load authoring data";

      setErr(message);
      setPolicy(null);
      setExperience(null);
      setTargets([]);
      setSensors(null);
      setDimensions(null);
      setValidation(null);
    } finally {
      setLoading(false);
    }
  }, [experienceID]);

  useEffect(() => {
    void load();
  }, [load]);

  const sensorsFacet = useMemo(() => {
    return policy?.facets["sensors"] ?? null;
  }, [policy]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">
          Experience Authoring
        </h1>

        <p className="text-sm text-muted-foreground">
          Policy-driven UI. No lifecycle or permission inference happens in
          the frontend.
        </p>
      </div>

      {loading ? (
        <Card>
          <CardHeader>
            <CardTitle>Loading…</CardTitle>
          </CardHeader>

          <CardContent className="text-sm text-muted-foreground">
            Fetching authoring data…
          </CardContent>
        </Card>
      ) : err ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load authoring data</AlertTitle>
          <AlertDescription>{err}</AlertDescription>
        </Alert>
      ) : policy && experience ? (
        <>
          <LifecycleHeader
            experienceId={experienceID}
            lifecycle={policy.lifecycle}
            activeView={activeView}
            onChangeView={setActiveView}
            onRefresh={load}
          />

          <ValidationSummary validation={validation} />

          {activeView === "draft" ? (
            <DraftView
              policy={policy}
              experience={experience}
              dimensions={dimensions}
              onRefresh={load}
            />
          ) : null}

          {activeView === "measurable" ? (
            <MeasurableView
              sensorsFacet={sensorsFacet}
              sensors={sensors}
            />
          ) : null}

          {activeView === "publishable" ? (
            <PublishableView targets={targets} />
          ) : null}

          {activeView === "operational" ? (
            <OperationalView policy={policy} />
          ) : null}
        </>
      ) : null}
    </div>
  );
}