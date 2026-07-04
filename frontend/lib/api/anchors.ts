// frontend/lib/api/anchors.ts

import { get, post, patch, del } from "./client";

/* ============================================================
 * Authoring Types (V2 Truth Layer)
 * ============================================================ */

import type {
  AnchorAuthoringOut,
  AnchorAuthoringCreate,
  AnchorAuthoringUpdate,
  AnchorRuleCreate,
  AnchorRuleOut,
  AnchorContextRequirementCreate,
  AnchorContextRequirementOut,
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
    patch<AnchorAuthoringUpdate, AnchorAuthoringOut>(
      `/api/anchors/${anchorID}`,
      data
    ),

  deleteAnchor: (anchorID: string) =>
    del<void>(`/api/anchors/${anchorID}`),

  /* ----------------------------------------------------------
   * AUTHORING — Anchor Rules (Determinism Only)
   * ---------------------------------------------------------- */

  addRule: (anchorID: string, data: AnchorRuleCreate) =>
    post<AnchorRuleCreate, AnchorRuleOut>(
      `/api/anchors/${anchorID}/rules`,
      data
    ),
  deleteRule: (ruleID: string) =>
    del<void>(`/api/anchors/rules/${ruleID}`),

  /* ----------------------------------------------------------
   * AUTHORING — Anchor Context Requirements
   * ---------------------------------------------------------- */

  listContextRequirements: (anchorID: string) =>
    get<AnchorContextRequirementOut[]>(
      `/api/anchors/${anchorID}/context-requirements`
    ),
  addContextRequirement: (
    anchorID: string,
    data: AnchorContextRequirementCreate
  ) =>
    post<AnchorContextRequirementCreate, AnchorContextRequirementOut>(
      `/api/anchors/${anchorID}/context-requirements`,
      data
    ),
  deleteContextRequirement: (requirementID: string) =>
    del<void>(`/api/anchors/context-requirements/${requirementID}`),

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
