"use client";

// Tier progress for one path. The same view is the Tiers tab of
// Class > Progress (components/progress/TierProgress.tsx).

import { useParams } from "next/navigation";
import { TierProgress } from "@/components/progress/TierProgress";

export default function PathProgressPage() {
  const { pathId } = useParams<{ pathId: string }>();
  return <TierProgress pathId={pathId} />;
}
