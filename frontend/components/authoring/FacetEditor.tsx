// frontend/components/authoring/FacetEditor.tsx

"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import type { FacetPolicy } from "@/lib/authoring/types";
import { DisabledReasons } from "@/components/authoring/ReasonBits";

import { frameworksApi } from "@/lib/api/frameworks";
import { experiencesApi } from "@/lib/api/experiences";
import type { FrameworkOut } from "@/lib/api/frameworks";
import type { ExperienceOut } from "@/lib/api/experiences";
import { anchorsApi } from "@/lib/api/anchors";
import type {
  AnchorAuthoringOut,
} from "@/lib/api/types/anchorsAuthoring";

/* ======================================================
 * Helpers
 * ====================================================== */

function statusBadge(status: FacetPolicy["status"]) {
  if (status === "green") return <Badge variant="secondary">green</Badge>;
  if (status === "yellow") return <Badge variant="outline">yellow</Badge>;
  return <Badge variant="destructive">red</Badge>;
}

/* ======================================================
 * Facet Editor Card
 * ====================================================== */

export function FacetEditorCard({
  name,
  facet,
  experience,
  onRefresh,
}: {
  name: string;
  facet: FacetPolicy;
  experience?: ExperienceOut;
  onRefresh?: () => Promise<void>;
}) {

  const { status, editor } = facet;
  const canEdit = editor.mode === "edit" && editor.enabled;

  const isFrameworks = name === "frameworks";
  const isAnchors = name === "anchors";


  const params = useParams();
  const experienceId =
    typeof params.experienceID === "string"
      ? params.experienceID
      : undefined;

  /* --------------------------------------------------
   * Framework catalog state (read-only)
   * -------------------------------------------------- */

  const [availableFrameworks, setAvailableFrameworks] =
    useState<FrameworkOut[]>([]);
  const [selectedFrameworkId, setSelectedFrameworkId] = useState<string>("");

  /* --------------------------------------------------
 * Anchors state (authoring)
 * -------------------------------------------------- */

const [anchors, setAnchors] = useState<AnchorAuthoringOut[]>([]);
const [anchorsLoading, setAnchorsLoading] = useState(false);

/* --------------------------------------------------
 * Load anchors (authoring)
 * -------------------------------------------------- */

useEffect(() => {
  if (!isAnchors) return;
  if (!experienceId) return;

  const eid = experienceId; // 🔒 narrow once, use everywhere

  async function loadAnchors() {
    setAnchorsLoading(true);
    try {
      const rows = await anchorsApi.listForExperience(eid);
      setAnchors(rows ?? []);
    } finally {
      setAnchorsLoading(false);
    }
  }

  void loadAnchors();
}, [isAnchors, experienceId]);



  /* --------------------------------------------------
   * Load framework catalog (once)
   * -------------------------------------------------- */

  useEffect(() => {
    if (!isFrameworks) return;

    async function load() {
      const all = await frameworksApi.list();
      setAvailableFrameworks(all ?? []);
    }

    void load();
  }, [isFrameworks]);
  if (!experience) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base capitalize">{name}</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Loading…
        </CardContent>
      </Card>
    );
  }

  /* --------------------------------------------------
   * Derived data
   * -------------------------------------------------- */

  const attachedFrameworkLinks = experience.frameworks ?? [];

  const frameworkById = useMemo(() => {
    return new Map(availableFrameworks.map((fw) => [fw.id, fw]));
  }, [availableFrameworks]);

  /* --------------------------------------------------
   * Attach (replace) framework
   * -------------------------------------------------- */

  async function attachFramework() {
  if (!experienceId || !selectedFrameworkId || !experience) return;

  // Preserve existing links
  const existing = experience.frameworks ?? [];

  // Prevent duplicates
  if (existing.some(f => f.framework_id === selectedFrameworkId)) {
    return;
  }

  const updated = [
    ...existing,
    {
      framework_id: selectedFrameworkId,
      is_primary: false,
      notes: null,
    },
  ];

  await experiencesApi.updateFrameworksFacet(experienceId, {
    frameworks: updated,
  });

  setSelectedFrameworkId("");

  if (onRefresh) {
  await onRefresh();
}
}


  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle className="text-base capitalize">{name}</CardTitle>
          <div className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            Status: {statusBadge(status)}
            <span className="text-muted-foreground">•</span>
            Mode: <Badge variant="outline">{editor.mode}</Badge>
          </div>
        </div>

        {/* Intent buttons (future use) */}
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={!canEdit}>
            Edit
          </Button>
          <Button size="sm" variant="outline" disabled={!canEdit}>
            Add
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
  {isFrameworks ? (
    /* --------------------------------------------------
     * Frameworks facet (REAL)
     * -------------------------------------------------- */
    <div className="space-y-3 text-sm">
      <div>
        <div className="font-medium mb-1">Attached frameworks</div>

        {attachedFrameworkLinks.length === 0 ? (
          <div className="text-muted-foreground">None attached</div>
        ) : (
          <ul className="list-disc pl-5">
            {attachedFrameworkLinks.map((link) => {
              const fw = frameworkById.get(link.framework_id);
              return (
                <li key={link.framework_id}>
                  {fw ? fw.name : "Unknown framework"}
                  {link.is_primary ? " (primary)" : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {canEdit ? (
        <div className="flex items-center gap-2">
          <select
            className="rounded-md border bg-background px-2 py-1 text-sm"
            value={selectedFrameworkId}
            onChange={(e) => setSelectedFrameworkId(e.target.value)}
          >
            <option value="">Select framework…</option>
            {availableFrameworks.map((fw) => (
              <option key={fw.id} value={fw.id}>
                {fw.name}
              </option>
            ))}
          </select>

          <Button
            size="sm"
            variant="outline"
            disabled={!selectedFrameworkId}
            onClick={attachFramework}
          >
            Attach
          </Button>
        </div>
      ) : null}
    </div>
  ) : isAnchors ? (
    /* --------------------------------------------------
     * Anchors facet (AUTHORING)
     * -------------------------------------------------- */
    <div className="space-y-3 text-sm">
      {anchorsLoading ? (
        <div className="text-muted-foreground">Loading anchors…</div>
      ) : anchors.length === 0 ? (
        <div className="text-muted-foreground">
          No anchors defined for this experience.
        </div>
      ) : (
        <ul className="space-y-2">
          {anchors.map((a) => (
            <li
              key={a.id}
              className="rounded-md border px-3 py-2"
            >
              <div className="flex items-center justify-between gap-4">
                <div>
                  <div className="font-medium">
                    {a.name}{" "}
                    <span className="text-muted-foreground">
                      ({a.key})
                    </span>
                  </div>

                  {a.description ? (
                    <div className="text-muted-foreground">
                      {a.description}
                    </div>
                  ) : null}

                  <div className="mt-1 text-xs text-muted-foreground">
                    {a.enabled ? "Enabled" : "Disabled"}
                  </div>
                </div>

                {canEdit ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={async () => {
                      await anchorsApi.addRule(a.id);
                      if (onRefresh) await onRefresh();
                    }}
                  >
                    Add rule
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      {canEdit ? (
        <Button
          size="sm"
          variant="outline"
          onClick={async () => {
            if (!experienceId) return;

            await anchorsApi.createAnchor({
              experience_id: experienceId,
              key: `anchor-${Date.now()}`,
              name: "New Anchor",
            });

            if (onRefresh) await onRefresh();
          }}
        >
          Add anchor
        </Button>
      ) : null}
    </div>
  ) : (
    /* --------------------------------------------------
     * Placeholder facets (INTENT ONLY)
     * -------------------------------------------------- */
    <div
      className={[
        "rounded-md border p-3 text-sm",
        editor.enabled ? "" : "opacity-60",
      ].join(" ")}
    >
      <div className="font-medium">Editor</div>
      <div className="text-muted-foreground">
        This facet editor UI will render here. For now, this is a placeholder
        proving policy-driven mode and enablement.
      </div>
    </div>
  )}

  {!editor.enabled ? (
    <DisabledReasons reasons={editor.reasons} />
  ) : null}
</CardContent>

    </Card>
  );
}
