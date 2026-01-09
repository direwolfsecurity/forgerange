"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AuthoringPolicyExplain } from "@/lib/authoring/types";

export function ExplainPanel({ explain }: { explain: AuthoringPolicyExplain }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Explainability</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div>
          <div className="font-medium">Blocking</div>
          {explain.blocking.length ? (
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {explain.blocking.map((b, idx) => (
                <li key={idx}>
                  <span className="font-medium">{b.facet}</span>: {b.reason}
                </li>
              ))}
            </ul>
          ) : (
            <div className="text-muted-foreground">None</div>
          )}
        </div>

        <div>
          <div className="font-medium">Warnings</div>
          {explain.warnings.length ? (
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {explain.warnings.map((w, idx) => (
                <li key={idx}>
                  <span className="font-medium">{w.facet}</span>: {w.reason}
                </li>
              ))}
            </ul>
          ) : (
            <div className="text-muted-foreground">None</div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
