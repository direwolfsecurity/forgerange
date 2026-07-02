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
import type { AnchorAuthoringOut } from "@/lib/api/types/anchorsAuthoring";
import { StatusBadge } from "@/components/authoring/StatusBadge";

/* ======================================================
 * Helpers
 * ====================================================== */

function statusBadge(status: FacetPolicy["status"]) {
  if (status === "green") {
    return (
      <Badge className="border-green-500/40 bg-green-500/20 text-green-300">
        green
      </Badge>
    );
  }

  if (status === "yellow") {
    return (
      <Badge className="border-amber-500/40 bg-amber-500/20 text-amber-300">
        yellow
      </Badge>
    );
  }

  return (
    <Badge className="border-red-500/40 bg-red-500/20 text-red-300">
      red
    </Badge>
  );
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
   * Framework catalog state
   * -------------------------------------------------- */

  const [availableFrameworks, setAvailableFrameworks] =
    useState<FrameworkOut[]>([]);
  const [selectedFrameworkId, setSelectedFrameworkId] =
    useState<string>("");

  /* --------------------------------------------------
   * Anchors state
   * -------------------------------------------------- */

  const [anchors, setAnchors] = useState<AnchorAuthoringOut[]>([]);
  const [anchorsLoading, setAnchorsLoading] = useState(false);

  /* --------------------------------------------------
   * Derived data
   *
   * IMPORTANT:
   * Hooks must be called before any conditional return.
   * -------------------------------------------------- */

  const attachedFrameworkLinks = useMemo(() => {
    return experience?.frameworks ?? [];
  }, [experience]);

  const frameworkById = useMemo(() => {
    return new Map(availableFrameworks.map((fw) => [fw.id, fw]));
  }, [availableFrameworks]);

  /* --------------------------------------------------
   * Load anchors
   * -------------------------------------------------- */

  useEffect(() => {
    if (!isAnchors) return;
    if (!experienceId) return;

    const eid = experienceId;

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
   * Load framework catalog
   * -------------------------------------------------- */

  useEffect(() => {
    if (!isFrameworks) return;

    async function loadFrameworks() {
      const all = await frameworksApi.list();
      setAvailableFrameworks(all ?? []);
    }

    void loadFrameworks();
  }, [isFrameworks]);

  /* --------------------------------------------------
   * Loading guard
   * -------------------------------------------------- */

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
   * Attach framework
   * -------------------------------------------------- */

  async function attachFramework() {
    if (!experienceId || !selectedFrameworkId || !experience) return;

    const existing = experience.frameworks ?? [];

    if (
      existing.some(
        (framework) => framework.framework_id === selectedFrameworkId
      )
    ) {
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
          Status: <StatusBadge status={status} />            
          <span className="text-muted-foreground">•</span>
            Mode: <Badge variant="outline">{editor.mode}</Badge>
          </div>
        </div>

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
          <div className="space-y-3 text-sm">
            <div>
              <div className="mb-1 font-medium">Attached frameworks</div>

              {attachedFrameworkLinks.length === 0 ? (
                <div className="text-muted-foreground">None attached</div>
              ) : (
                <ul className="list-disc pl-5">
                  {attachedFrameworkLinks.map((link) => {
                    const framework = frameworkById.get(link.framework_id);

                    return (
                      <li key={link.framework_id}>
                        {framework ? framework.name : "Unknown framework"}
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
                  onChange={(event) =>
                    setSelectedFrameworkId(event.target.value)
                  }
                >
                  <option value="">Select framework…</option>

                  {availableFrameworks.map((framework) => (
                    <option key={framework.id} value={framework.id}>
                      {framework.name}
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
          <div className="space-y-3 text-sm">
            {anchorsLoading ? (
              <div className="text-muted-foreground">
                Loading anchors…
              </div>
            ) : anchors.length === 0 ? (
              <div className="text-muted-foreground">
                No anchors defined for this experience.
              </div>
            ) : (
              <ul className="space-y-2">
                {anchors.map((anchor) => (
                  <li
                    key={anchor.id}
                    className="rounded-md border px-3 py-2"
                  >
                    <div className="flex items-center justify-between gap-4">
                      <div>
                        <div className="font-medium">
                          {anchor.name}{" "}
                          <span className="text-muted-foreground">
                            ({anchor.key})
                          </span>
                        </div>

                        {anchor.description ? (
                          <div className="text-muted-foreground">
                            {anchor.description}
                          </div>
                        ) : null}

                        <div className="mt-1 text-xs text-muted-foreground">
                          {anchor.enabled ? "Enabled" : "Disabled"}
                        </div>
                      </div>

                      {canEdit ? (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={async () => {
                            await anchorsApi.addRule(anchor.id);

                            if (onRefresh) {
                              await onRefresh();
                            }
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

                  if (onRefresh) {
                    await onRefresh();
                  }
                }}
              >
                Add anchor
              </Button>
            ) : null}
          </div>
        ) : (
          <div
            className={[
              "rounded-md border p-3 text-sm",
              editor.enabled ? "" : "opacity-60",
            ].join(" ")}
          >
            <div className="font-medium">Editor</div>

            <div className="text-muted-foreground">
              This facet editor UI will render here. For now, this is a
              placeholder proving policy-driven mode and enablement.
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