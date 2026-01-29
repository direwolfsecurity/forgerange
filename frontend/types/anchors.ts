// ---------------------------------------------
// Anchor Definition (declared assertion)
// ---------------------------------------------
export interface AnchorDefinition {
  id: string;
  experience_id: string;

  label: string;
  description?: string;

  dimension: string;

  assumptions?: {
    dreyfus_level?: string;
    instruction_explicitness?: string;
    [key: string]: unknown;
  };
}

// ---------------------------------------------
// Anchor (experience-bound instance)
// ---------------------------------------------
export interface Anchor {
  id: string;
  experience_id: string;
  anchor_definition_id: string;
}

// ---------------------------------------------
// Anchor Progress (participant-scoped truth)
// ---------------------------------------------
export interface AnchorProgress {
  anchor_id: string;
  anchor_definition_id: string;

  asserted: boolean;
  anchor_award_id?: string;
  asserted_at?: string; // ISO-8601
}

// ---------------------------------------------
// Anchor Award Trace (raw evidence)
// ---------------------------------------------
export interface AnchorTraceEvent {
  sensor: string;
  timestamp: string;
  raw_event: unknown;
}

export interface AnchorAwardTrace {
  anchor_award_id: string;
  events: AnchorTraceEvent[];
}
// Evidence trace rows returned by api.getAnchorTrace()
export interface AnchorTraceRow {
  // keep these permissive until we confirm exact swagger fields
  sensor?: string;
  timestamp?: string;
  kind?: string;
  message?: string;
  payload?: unknown;

  // allow additional backend-provided keys without breaking builds
  [key: string]: unknown;
}
