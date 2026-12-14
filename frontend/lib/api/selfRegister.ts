// lib/api/selfRegister.ts
//
// One-time enrollment codes for dw-register (the range package a server uses
// to add itself to the inventory). Types mirror app/schemas/self_register.py.

import { del, get, post } from "./client";

export interface EnrollCode {
  id: string;
  side: "blue" | "red";
  team_id: string | null;
  team_name: string | null;
  label: string;
  uses_left: number;
  expires_at: string;
  created_at: string;
  last_used_at: string | null;
  // Only in the answer that made it: the code is never stored.
  code: string | null;
}

export interface EnrollCodeIn {
  hours: number;
  uses: number;
  label: string;
}

export const selfRegisterApi = {
  listTeamEnrollCodes: (teamId: string) =>
    get<EnrollCode[]>(`/api/teams/${teamId}/enroll-codes`),
  makeTeamEnrollCode: (teamId: string, body: EnrollCodeIn) =>
    post<EnrollCodeIn, EnrollCode>(`/api/teams/${teamId}/enroll-codes`, body),
  listEnrollCodes: () => get<EnrollCode[]>("/api/range/enroll-codes"),
  makeRedEnrollCode: (body: EnrollCodeIn) =>
    post<EnrollCodeIn, EnrollCode>("/api/range/enroll-codes/red", body),
  deleteEnrollCode: (id: string) => del<null>(`/api/range/enroll-codes/${id}`),
};
