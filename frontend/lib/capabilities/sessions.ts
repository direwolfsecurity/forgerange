import type { Capability } from "@/lib/nav/navRegistry";

/**
 * Session completion view access. Same view for student and instructor —
 * play:access (participant) or content:read/content:write (instructor+).
 * Coarse-grained: this does not check "is this caller the session's own
 * participant" — that ownership check is a follow-up, matching the backend
 * route's own stated limit (app/routes/read/session_completion.py).
 */
export function canReadSessionCompletion(capabilities: Capability[]): boolean {
  return (
    capabilities.includes("*") ||
    capabilities.includes("play:access") ||
    capabilities.includes("content:read") ||
    capabilities.includes("content:write")
  );
}
