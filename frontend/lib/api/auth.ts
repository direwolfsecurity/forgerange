// lib/api/auth.ts
import { get, post, del } from "./client";
import type { CurrentUser } from "@/types/auth";

export interface PhoneCodeState {
  /** Teacher and admin accounts only. */
  allowed: boolean;
  on: boolean;
  recovery_left: number;
}

/** What the server said, without the client's "API error 403: " in front. */
export function plainError(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

/** Did this fail because a phone code is needed (or the one typed was wrong)? */
export function needsPhoneCode(err: unknown): boolean {
  return err instanceof Error && /^API error 403: .*phone/i.test(err.message);
}

export const authApi = {
  // code: only for people who turned on a phone code. Without it they get a 403.
  login: (username: string, password: string, code = ""): Promise<void> =>
    post("/api/login", { username, password, code }),

  phoneCode: () => get<PhoneCodeState>("/api/me/phone-code"),
  startPhoneCode: (password: string) =>
    post<{ password: string }, { secret: string; picture: string }>("/api/me/phone-code/start", { password }),
  confirmPhoneCode: (code: string) =>
    post<{ code: string }, { recovery_codes: string[] }>("/api/me/phone-code/confirm", { code }),
  turnOffPhoneCode: (password: string, code: string) =>
    post<{ password: string; code: string }, null>("/api/me/phone-code/off", { password, code }),

  logout: (): Promise<void> =>
    del("/api/logout"),

  me: (): Promise<CurrentUser> =>
    get<CurrentUser>("/api/me"),

  // Coarse, nav/affordance-gating capability set (backend-resolved).
  // Fine-grained "can I act on THIS resource" gating stays in per-resource
  // policy responses (e.g. the authoring-policy endpoint).
  myCapabilities: (): Promise<string[]> =>
    get<{ capabilities: string[] }>("/api/me/capabilities").then(
      (r) => r.capabilities
    ),
};
