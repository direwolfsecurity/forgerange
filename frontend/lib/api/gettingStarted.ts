// lib/api/gettingStarted.ts
//
// Home, for a teacher: which first steps are done (app/routes/getting_started.py).

import { get } from "./client";

export interface GettingStarted {
  has_server: boolean;
  /** Adding servers is for the platform admin only. */
  can_add_server: boolean;
  classes: number;
  players: number;
  teams: number;
  teams_with_server: number;
}

export const gettingStartedApi = {
  gettingStarted: () => get<GettingStarted>("/api/getting-started"),
};
