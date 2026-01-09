"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

import type { FacetPolicy } from "@/lib/authoring/types";
import { DisabledReasons } from "@/components/authoring/ReasonBits";

function statusBadge(status: FacetPolicy["status"]) {
  // No custom colors; use variants only
  if (status === "green") return <Badge variant="secondary">green</Badge>;
  if (status === "yellow") return <Badge variant="outline">yellow</Badge>;
  return <Badge variant="destructive">red</Badge>;
}

export function FacetEditorCard({
  name,
  facet,
}: {
  name: string;
  facet: FacetPolicy;
}) {
  const { status, editor } = facet;

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle className="text-base">{name}</CardTitle>
          <div className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            Status: {statusBadge(status)}
            <span className="text-muted-foreground">•</span>
            Mode: <Badge variant="outline">{editor.mode}</Badge>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        {/* Render-only placeholder for Step 4:
            The actual facet forms/editors (frameworks/dimensions/anchors/etc.)
            will be slotted in later, but their enabled/disabled state must be driven by editor.* only.
        */}
        <div
          className={[
            "rounded-md border p-3 text-sm",
            editor.enabled ? "" : "opacity-60",
          ].join(" ")}
        >
          <div className="font-medium">Editor</div>
          <div className="text-muted-foreground">
            This facet editor UI will render here. For now, this is a placeholder
            proving policy-driven mode/enablement.
          </div>
        </div>

        {!editor.enabled ? <DisabledReasons reasons={editor.reasons} /> : null}
      </CardContent>
    </Card>
  );
}
