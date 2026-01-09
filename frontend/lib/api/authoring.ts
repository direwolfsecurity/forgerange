import { get } from "./client";
import type { AuthoringPolicy } from "@/lib/authoring";

export async function getAuthoringPolicy(experienceId: string) {
  return get<AuthoringPolicy>(
    `/api/read/experiences/${experienceId}/authoring-policy`
  );
}
