export type LifecycleState = "draft" | "measurable" | "publishable" | "operational";
export type FacetStatus = "green" | "yellow" | "red";
export type EditorMode = "edit" | "read" | "locked";

export type PolicyReason = {
  code: string;
  message: string;
};

export type TransitionPolicy = {
  allowed: boolean;
  reasons: PolicyReason[];
};

export type AuthoringLifecycle = {
  current: LifecycleState;
  can_transition_to: Record<LifecycleState, TransitionPolicy>;
};

export type FacetEditorPolicy = {
  mode: EditorMode;
  enabled: boolean;
  reasons: PolicyReason[];
};

export type FacetPolicy = {
  status: FacetStatus;
  editor: FacetEditorPolicy;
};

export type AuthoringPolicyExplain = {
  blocking: Array<{ facet: string; reason: string; [k: string]: any }>;
  warnings: Array<{ facet: string; reason: string; [k: string]: any }>;
  facet_status: Record<string, FacetStatus>;
};

export type AuthoringPolicy = {
  lifecycle: AuthoringLifecycle;
  facets: Record<string, FacetPolicy>;
  actions: Record<string, { enabled: boolean; reasons: PolicyReason[] }>;
  explain: AuthoringPolicyExplain;
};
