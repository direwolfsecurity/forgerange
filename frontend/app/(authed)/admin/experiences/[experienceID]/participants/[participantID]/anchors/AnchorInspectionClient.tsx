"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type {
  AnchorProgress,
  AnchorTraceRow,
} from "@/lib/api/readAnchors";

interface Props {
  experienceID: string;
  participantID: string;
}

export default function AnchorInspectionClient({
  experienceID,
  participantID,
}: Props) {
  const [progress, setProgress] = useState<AnchorProgress[]>([]);
  const [traces, setTraces] = useState<Record<string, AnchorTraceRow[]>>({});
  const [experienceState, setExperienceState] =
    useState<string | null>(null);

  useEffect(() => {
    async function load() {
      const [anchors, state] = await Promise.all([
        api.getAnchorProgress(experienceID, participantID),
        api.getExperienceState(experienceID, participantID),
      ]);

      setProgress(anchors);
      setExperienceState(state.experience_state);
    }

    load();
  }, [experienceID, participantID]);

  async function loadTrace(anchorAwardId: string) {
    if (traces[anchorAwardId]) return;

    const rows = await api.getAnchorTrace(anchorAwardId);
    setTraces((prev) => ({
      ...prev,
      [anchorAwardId]: rows,
    }));
  }

  return (
    <div style={{ padding: 24 }}>
      <h1>Anchor Inspection</h1>

      {experienceState && (
        <p>
          <strong>Experience State:</strong> {experienceState}
        </p>
      )}

      {progress.map((a) => (
        <div
          key={a.anchor_id}
          style={{
            marginTop: 16,
            padding: 16,
            border: "1px solid #ddd",
          }}
        >
          <h3>{a.anchor_name}</h3>

          {a.anchor_description && <p>{a.anchor_description}</p>}

          <p>
            <strong>Anchor Key:</strong> {a.anchor_key}
          </p>

          <p>
            <strong>Awarded:</strong> {a.awarded ? "Yes" : "No"}
          </p>

          <p>
            <strong>Rules Evaluated:</strong> {a.rule_count}
          </p>

          {a.awarded && a.awarded_at && (
            <p>
              <strong>Awarded At:</strong> {a.awarded_at}
            </p>
          )}

          {a.awarded && a.evidence_record_id && (() => {
  const evidenceId = a.evidence_record_id;

  return (
    <>
      <button onClick={() => loadTrace(evidenceId)}>
        Load Evidence
      </button>

      {traces[evidenceId] && (
        <details open>
          <summary>Evidence Trace</summary>
          <pre>
            {JSON.stringify(traces[evidenceId], null, 2)}
          </pre>
        </details>
      )}
    </>
  );
})()}

        </div>
      ))}
    </div>
  );
}
