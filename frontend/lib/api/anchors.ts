// frontend/lib/api/anchors.ts

import { get, post, put, del } from "./client";

/* ============================================================
 * Authoring Types (V2 Truth Layer)
 * ============================================================ */

import type {
  AnchorAuthoringOut,
  AnchorAuthoringCreate,
  AnchorAuthoringUpdate,
} from "./types/anchorsAuthoring";

/* ============================================================
 * Runtime / Read-Lens Types (Legacy, Intentional)
 * ============================================================ */

import type {
  AnchorProgress,
  AnchorAwardTrace,
} from "@/types/anchors";

/* ============================================================
 * Anchors API
 * ============================================================ */

export const anchorsApi = {
  /* ----------------------------------------------------------
   * AUTHORING — Anchor Truth (V2)
   * ---------------------------------------------------------- */

  listForExperience: (experienceID: string) =>
    get<AnchorAuthoringOut[]>(
      `/api/anchors/experiences/${experienceID}`
    ),

  createAnchor: (data: AnchorAuthoringCreate) =>
    post<AnchorAuthoringCreate, AnchorAuthoringOut>(
      `/api/anchors`,
      data
    ),

  updateAnchor: (
    anchorID: string,
    data: AnchorAuthoringUpdate
  ) =>
    put<AnchorAuthoringUpdate, AnchorAuthoringOut>(
      `/api/anchors/${anchorID}`,
      data
    ),

  /* ----------------------------------------------------------
   * AUTHORING — Anchor Rules (Determinism Only)
   * ---------------------------------------------------------- */

  addRule: (anchorID: string) =>
  post<Record<string, never>, unknown>(
    `/api/anchors/${anchorID}/rules`,
    {}
  ),
  deleteRule: (ruleID: string) =>
    del<void>(`/api/anchors/rules/${ruleID}`),

  /* ----------------------------------------------------------
   * RUNTIME — Read Lenses (Out of Scope for Authoring)
   * ---------------------------------------------------------- */

  getProgressForParticipant: (
    experienceID: string,
    participantID: string
  ) =>
    get<AnchorProgress[]>(
      `/api/read/experiences/${experienceID}/participants/${participantID}/anchors`
    ),

  getAwardTrace: (anchorAwardID: string) =>
    get<AnchorAwardTrace>(
      `/api/read/anchor-awards/${anchorAwardID}/trace`
    ),
};
