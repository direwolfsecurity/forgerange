// frontend/app/(authed)/admin/experiences/[experienceID]/authoring/page.tsx
"use client";

import { useEffect, useMemo, useState } from "react";
import type { LifecycleView } from "@/lib/authoring/types";
import { Badge } from "@/components/ui/badge";

import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { experiencesApi } from "@/lib/api/experiences";
import { targetInstancesApi } from "@/lib/api/targetInstances";
import { adaptAuthoringPolicy } from "@/lib/authoring/adapters";

import type { AuthoringPolicy } from "@/lib/authoring/types";
import type { ExperienceOut } from "@/lib/api/experiences";

import {
  LifecycleHeader,
  FacetEditorCard,
  ExplainPanel,
} from "@/components/authoring";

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
    ] = await Promise.all([
      api.getAuthoringPolicy(experienceID),
      experiencesApi.get(experienceID),
      api.getExperienceValidation(experienceID),
      targetInstancesApi.listTargetInstances({
        experience_id: experienceID,
      }),
    ]);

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

  const facetEntries = useMemo(() => {
    if (!policy) return [];
    return Object.entries(policy.facets).sort(([a], [b]) =>
      a.localeCompare(b)
    );
  }, [policy]);
  const sensorsFacet = useMemo(() => {
  if (!policy) return null;
  return policy.facets["sensors"] ?? null;
}, [policy]);
const targetsFacet = useMemo(() => {
  if (!policy) return null;
  return policy.facets["targets"] ?? null;
}, [policy]);

  const draftFacetEntries = useMemo(() => {
    if (!policy) return [];
    return Object.entries(policy.facets)
      .filter(([name]) => name !== "targets")
      .sort(([a], [b]) => a.localeCompare(b));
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

          {activeView === "draft" ? (
  <>
    <div className="grid gap-4 md:grid-cols-2">
      {draftFacetEntries.map(([name, facet]) => (
        <FacetEditorCard
          key={name}
          name={name}
          facet={facet}
          experience={experience}
          onRefresh={load}
        />
      ))}
    </div>

    <ExplainPanel explain={policy.explain} />
  </>
) : null}

{activeView === "measurable" ? (
  <>
    {/* Existing Measurable Inspection card stays as-is */}

    <Card>
      <CardHeader>
        <CardTitle>Sensors (Inspection)</CardTitle>
      </CardHeader>
      <CardContent className="text-sm space-y-3">
        {!sensorsFacet ? (
          <p className="text-muted-foreground">
            No sensor policy available.
          </p>
        ) : (
          <>
            <div className="flex items-center gap-2">
              <span className="font-medium">Status:</span>
              <Badge
                variant={
                  sensorsFacet.status === "green"
                    ? "default"
                    : sensorsFacet.status === "yellow"
                    ? "secondary"
                    : "destructive"
                }
              >
                {sensorsFacet.status}
              </Badge>
            </div>

            <p className="text-muted-foreground">
              Sensors determine whether evidence can be generated for the
              declared dimensions. Sensor readiness affects measurability,
              not deployability.
            </p>

            {sensorsFacet.editor?.reasons?.length ? (
              <div className="space-y-1">
                <div className="font-medium">Notes</div>
                <ul className="list-disc pl-5 text-muted-foreground">
                  {sensorsFacet.editor.reasons.map((r, i) => (
                    <li key={i}>{r.message}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </>
        )}
      </CardContent>
    </Card>
  </>
) : null}


{activeView === "publishable" ? (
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
) : null}


{activeView === "operational" ? (
  <Card>
    <CardHeader>
      <CardTitle>Operational Inspection</CardTitle>
    </CardHeader>
    <CardContent className="text-sm text-muted-foreground">
      This view evaluates runtime safety, reset policies, and repeatability.
      Operational checks are read-only.
    </CardContent>
  </Card>
) : null}


          <ExplainPanel explain={policy.explain} />
        </>
      ) : null}
    </div>
  );
}
