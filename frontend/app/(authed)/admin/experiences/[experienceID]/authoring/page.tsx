"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { adaptAuthoringPolicy } from "@/lib/authoring/adapters";
import { experiencesApi } from "@/lib/api/experiences";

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

  const experienceIDParam = params.experienceID as string | undefined;

  if (!experienceIDParam) {
    throw new Error(
      "ExperienceAuthoringPage loaded without experienceID param"
    );
  }

  // 🔒 Narrow once, use everywhere
  const experienceID: string = experienceIDParam;

  const [policy, setPolicy] = useState<AuthoringPolicy | null>(null);
  const [experience, setExperience] = useState<ExperienceOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  /* --------------------------------------------------
   * Load
   * -------------------------------------------------- */

  async function load() {
    setLoading(true);
    setErr(null);

    try {
      const [rawPolicy, exp] = await Promise.all([
        api.getAuthoringPolicy(experienceID),
        experiencesApi.get(experienceID),
      ]);

      setPolicy(adaptAuthoringPolicy(rawPolicy));
      setExperience(exp);
    } catch (e: unknown) {
      const msg =
        e instanceof Error ? e.message : "Failed to load authoring data";
      setErr(msg);
      setPolicy(null);
      setExperience(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
          {/* Lifecycle */}
          <LifecycleHeader lifecycle={policy.lifecycle} />

          {/* Facets */}
          <div className="grid gap-4 md:grid-cols-2">
            {facetEntries.map(([name, facet]) => (
              <FacetEditorCard
                key={name}
                name={name}
                facet={facet}
                experience={experience}
                onRefresh={load}
              />
            ))}
          </div>

          {/* Explainability */}
          <ExplainPanel explain={policy.explain} />
        </>
      ) : null}
    </div>
  );
}
