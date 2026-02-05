"use client";

import { FacetEditorCard, ExplainPanel } from "@/components/authoring";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AuthoringPolicy } from "@/lib/authoring/types";
import type { ExperienceOut } from "@/lib/api/experiences";
import type { DimensionsForExperienceResponse } from "@/lib/api/dimensions";

interface DraftViewProps {
  policy: AuthoringPolicy;
  experience: ExperienceOut;
  dimensions: DimensionsForExperienceResponse | null;
  onRefresh: () => Promise<void>;
}

export function DraftView({
  policy,
  experience,
  dimensions,
  onRefresh,
}: DraftViewProps) {
  const draftFacetEntries = Object.entries(policy.facets)
    .filter(
      ([name]) =>
        !["targets", "sensors", "dimensions"].includes(name)
    )
    .sort(([a], [b]) => a.localeCompare(b));

  const declaredDimensions = dimensions?.dimensions ?? [];

  return (
    <div className="space-y-6">
      {/* --------------------------------------------------
       * Editable Draft Facets
       * -------------------------------------------------- */}
      <div className="grid gap-4 md:grid-cols-2">
        {draftFacetEntries.map(([name, facet]) => (
          <FacetEditorCard
            key={name}
            name={name}
            facet={facet}
            experience={experience}
            onRefresh={onRefresh}
          />
        ))}
      </div>

      {/* --------------------------------------------------
       * Dimensions (Declared / Inspection Only)
       * -------------------------------------------------- */}
      <Card>
        <CardHeader>
          <CardTitle>Dimensions (Declared)</CardTitle>
        </CardHeader>

        <CardContent className="text-sm space-y-3">
          <p className="text-muted-foreground">
            Dimensions define what this experience can measure.
            They do not imply sensors or scoring.
          </p>

          {declaredDimensions.length === 0 ? (
            <div className="text-muted-foreground">
              No dimensions are declared for this experience.
            </div>
          ) : (
            <ul className="space-y-2">
              {declaredDimensions.map((d) => (
                <li
                  key={d.key}
                  className="rounded border px-3 py-2 space-y-1"
                >
                  <div className="font-medium">{d.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {d.description}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    Key: {d.key}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* --------------------------------------------------
       * Explainability
       * -------------------------------------------------- */}
      <ExplainPanel explain={policy.explain} />
    </div>
  );
}
