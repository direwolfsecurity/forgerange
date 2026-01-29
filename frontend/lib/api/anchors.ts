import { get } from "./client";
import {
  Anchor,
  AnchorDefinition,
  AnchorProgress,
  AnchorAwardTrace,
} from "@/types/anchors";

export const anchorsApi = {
  listAnchorsForExperience: (experienceID: string) =>
    get<Anchor[]>(`/api/anchors/experiences/${experienceID}`),

  listAnchorDefinitionsForExperience: (experienceID: string) =>
    get<AnchorDefinition[]>(
      `/api/read/anchor-definitions?experience_id=${experienceID}`
    ),

  getAnchorProgressForParticipant: (
    experienceID: string,
    participantID: string
  ) =>
    get<AnchorProgress[]>(
      `/api/read/experiences/${experienceID}/participants/${participantID}/anchors`
    ),

  getAnchorAwardTrace: (anchorAwardID: string) =>
    get<AnchorAwardTrace>(
      `/api/read/anchor-awards/${anchorAwardID}/trace`
    ),
};
