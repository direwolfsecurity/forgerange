"use client";

import type { PolicyReason } from "@/lib/authoring/types";

export function DisabledReasons({ reasons }: { reasons: PolicyReason[] }) {
  if (!reasons?.length) return null;

  return (
    <div className="max-w-[420px] text-xs text-muted-foreground">
      <ul className="list-disc pl-5">
        {reasons.map((r, i) => (
          <li key={`${r.code}-${i}`}>
            <span className="font-medium">{r.code}</span>: {r.message}
          </li>
        ))}
      </ul>
    </div>
  );
}
