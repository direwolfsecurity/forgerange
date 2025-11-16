// types/anchor.ts
export interface Anchor {
  id: string;
  target_id: string | null;
  name: string;
  description?: string | null;
  points: number;
  cvss_weight?: number | null;
  mitre_technique_id?: string | null;
  mitre_tactic_id?: string | null;
  created_at: string; // ISO timestamp
}

export interface AnchorCreate {
  target_id?: string | null;
  name: string;
  description?: string | null;
  points?: number;
  cvss_weight?: number | null;
  mitre_technique_id?: string | null;
  mitre_tactic_id?: string | null;
}

export interface AnchorUpdate {
  target_id?: string | null;
  name?: string;
  description?: string | null;
  points?: number;
  cvss_weight?: number | null;
  mitre_technique_id?: string | null;
  mitre_tactic_id?: string | null;
}

