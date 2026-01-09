"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

import type { AuthoringPolicy } from "@/lib/authoring/types";
import {
  LifecycleHeader,
  FacetEditorCard,
  ExplainPanel,
} from "@/components/authoring";


import { useParams } from "next/navigation";

export default function ExperienceAuthoringPage() {
  const params = useParams();
  const experienceID = params.experienceID as string;

if (!experienceID) {
    throw new Error("ExperienceAuthoringPage loaded without experienceID param");
  }
  const [policy, setPolicy] = useState<AuthoringPolicy | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [err, setErr] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setErr(null);

    try {
      const policy = await api.getAuthoringPolicy(experienceID);
      setPolicy(policy);
    } catch (e: any) {
      setErr(e?.response?.data?.detail ?? e?.message ?? "Failed to load authoring policy");
      setPolicy(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
  if (!experienceID) {
  throw new Error("ExperienceAuthoringPage loaded without experienceID param");
}

  void load();
  // eslint-disable-next-line react-hooks/exhaustive-deps
}, [experienceID]);


  const facetEntries = useMemo(() => {
    if (!policy) return [];
    return Object.entries(policy.facets).sort(([a], [b]) => a.localeCompare(b));
  }, [policy]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Experience Authoring</h1>
          <p className="text-sm text-muted-foreground">
            Policy-driven UI. No lifecycle or permission inference happens in the frontend.
          </p>
        </div>
      </div>

      {loading ? (
        <Card>
          <CardHeader>
            <CardTitle>Loading…</CardTitle>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Fetching authoring policy…
          </CardContent>
        </Card>
      ) : err ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load authoring policy</AlertTitle>
          <AlertDescription>{err}</AlertDescription>
        </Alert>
      ) : policy ? (
        <>
          {/* Step 2: Lifecycle header */}
          <LifecycleHeader lifecycle={policy.lifecycle} />

          {/* Facets */}
          <div className="grid gap-4 md:grid-cols-2">
            {facetEntries.map(([name, facet]) => (
              <FacetEditorCard key={name} name={name} facet={facet} />
            ))}
          </div>

          {/* Explainability */}
          <ExplainPanel explain={policy.explain} />

          {/* NOTE: Save/mutations are Step 5. For now, read-only rendering only. */}
        </>
      ) : null}
    </div>
  );
}
