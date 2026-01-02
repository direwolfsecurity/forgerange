// ForgeRange V2 — Read-Side API Stubs
// These are COPY-PASTE SAFE and align with the V2 endpoint freeze.
// Place in: frontend/lib/api/read.ts

import { get, post } from "./client";

// ------------------------------
// Learner Read Models
// ------------------------------

export const getParticipantState = (participantId: string) =>
  get(`/api/read/participants/${participantId}/state`);

export const getParticipantSkills = (participantId: string) =>
  get(`/api/read/participants/${participantId}/skills`);

export const getParticipantAnchorProposals = (participantId: string) =>
  get(`/api/read/participants/${participantId}/anchor-proposals`);

export const getParticipantTimeline = (participantId: string) =>
  get(`/api/read/participants/${participantId}/timeline`);

// ------------------------------
// Instructor Read Models
// ------------------------------

export const getExperienceParticipantStates = (experienceId: string) =>
  get(`/api/read/experiences/${experienceId}/participants/state`);

export const getExperienceSkills = (experienceId: string) =>
  get(`/api/read/experiences/${experienceId}/skills`);

export const getExperienceTimeline = (experienceId: string) =>
  get(`/api/read/experiences/${experienceId}/timeline`);

export const getExperienceAnchorCoverage = (experienceId: string) =>
  get(`/api/read/experiences/${experienceId}/anchor-coverage`);

// ------------------------------
// Org / Team Metrics (Internal)
// ------------------------------

export const getOrgMetrics = (orgId: string) =>
  get(`/api/read/orgs/${orgId}/metrics`);

export const getTeamMetrics = (teamId: string) =>
  get(`/api/read/teams/${teamId}/metrics`);

// ------------------------------
// Write Path (Explicit, Instructor)
// ------------------------------

export const createAnchorAward = (payload: {
  anchor_id: string;
  participant_id: string;
  evidence_ids?: string[];
}) =>
  post(`/api/anchor-awards`, payload);
