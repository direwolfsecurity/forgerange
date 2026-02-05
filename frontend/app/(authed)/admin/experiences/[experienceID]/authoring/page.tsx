// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/page.tsx
"use client";

import { useEffect, useMemo, useState } from "react";
import type { LifecycleView } from "@/lib/authoring/types";
import type {
  SensorsForExperienceResponse,
} from "@/lib/api/sensors";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { experiencesApi } from "@/lib/api/experiences";
import { targetInstancesApi } from "@/lib/api/targetInstances";
import { adaptAuthoringPolicy } from "@/lib/authoring/adapters";
import { LifecycleHeader } from "@/components/authoring";

import type { AuthoringPolicy } from "@/lib/authoring/types";
import type { ExperienceOut } from "@/lib/api/experiences";
import { DraftView } from "./views/DraftView";
import { MeasurableView } from "./views/MeasurableView";
import { PublishableView } from "./views/PublishableView";
import { OperationalView } from "./views/OperationalView";
import { sensorsApi } from "@/lib/api/sensors";
import { dimensionsApi } from "@/lib/api/dimensions";

import type {
  DimensionsForExperienceResponse,
} from "@/lib/api/dimensions";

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
import { set } from "zod";

/* ======================================================
 * Page
 * ====================================================== */



export default function ExperienceAuthoringPage() {
 const params = useParams();
const experienceIDParam = params.experienceID;

if (typeof experienceIDParam !== "string") {
  throw new Error("ExperienceAuthoringPage loaded without experienceID");
}

const experienceID: string = experienceIDParam;


  if (!experienceID) {
    throw new Error("ExperienceAuthoringPage loaded without experienceID");
  }

  const [policy, setPolicy] = useState<AuthoringPolicy | null>(null);
  const [experience, setExperience] = useState<ExperienceOut | null>(null);
  const [validation, setValidation] = useState<any | null>(null);
  const [targets, setTargets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);
  const [activeView, setActiveView] = useState<LifecycleView>("draft");
  const [sensors, setSensors] =
  useState<SensorsForExperienceResponse | null>(null);
  const [dimensions, setDimensions] =
  useState<DimensionsForExperienceResponse | null>(null);


  /* --------------------------------------------------
   * Load
   * -------------------------------------------------- */

  async function load() {
  setLoading(true);
  setErr(null);

  try {
    const [
  rawPolicy,
  exp,
  validationResult,
  targetInstances,
  sensorsResult,
  dimensionsResult,
] = await Promise.all([
  api.getAuthoringPolicy(experienceID),
  experiencesApi.get(experienceID),
  api.getExperienceValidation(experienceID),
  targetInstancesApi.listTargetInstances({
    experience_id: experienceID,
  }),
  sensorsApi.getByExperience(experienceID),
  dimensionsApi.getByExperience(experienceID),
 ]);

setSensors(sensorsResult);
setDimensions(dimensionsResult);

    setPolicy(adaptAuthoringPolicy(rawPolicy));
    setExperience(exp);
    setValidation(validationResult);
    setTargets(targetInstances); // or setTargetInstances
  } catch (e: unknown) {
    const msg =
      e instanceof Error ? e.message : "Failed to load authoring data";
    setErr(msg);
    setPolicy(null);
    setExperience(null);
    setValidation(null);
    setTargets([]);
    setSensors(null);
    setDimensions(null);
  } finally {
    setLoading(false);
  }
}


  useEffect(() => {
    void load();
  }, [experienceID]);

  /* --------------------------------------------------
   * Derived
   * -------------------------------------------------- */

  const sensorsFacet = useMemo(() => {
  if (!policy) return null;
  return policy.facets["sensors"] ?? null;
}, [policy]);

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Experience Authoring</h1>
        <p className="text-sm text-muted-foreground">
          Policy-driven UI. No lifecycle or permission inference happens in the
          frontend.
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
            lifecycle={policy.lifecycle}
            activeView={activeView}
            onChangeView={setActiveView}
          />

          {activeView === "draft" && (
            <DraftView
              policy={policy}
              experience={experience}
              dimensions={dimensions}
              onRefresh={load}
            />
          )}


          {activeView === "measurable" && (
            <MeasurableView
              sensorsFacet={sensorsFacet}
              sensors={sensors}
            />
          )}

          {activeView === "publishable" && (
            <PublishableView targets={targets} />
          )}

          {activeView === "operational" && (
            <OperationalView policy={policy} />
          )}
        </>
      ) : null}
</div>);
}