// frontend/components/authoring/StatusBadge.tsx

"use client";

import { Badge } from "@/components/ui/badge";

type Status = "green" | "yellow" | "red";

interface StatusBadgeProps {
  status: Status;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  if (status === "green") {
    return (
      <Badge
        variant="outline"
        className="border-green-500/40 bg-green-500/15 text-green-300"
      >
        green
      </Badge>
    );
  }

  if (status === "yellow") {
    return (
      <Badge
        variant="outline"
        className="border-amber-500/40 bg-amber-500/15 text-amber-300"
      >
        yellow
      </Badge>
    );
  }

  return (
    <Badge
      variant="outline"
      className="border-red-500/40 bg-red-500/15 text-red-300"
    >
      red
    </Badge>
  );
}