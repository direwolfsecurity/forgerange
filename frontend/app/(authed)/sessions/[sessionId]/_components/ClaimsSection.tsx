// frontend/app/(authed)/sessions/[sessionId]/_components/ClaimsSection.tsx
//
// Every attempt made in this session, awards or not: evidence, not a
// penalty. A contradiction says only that the flag belongs to another
// session; staff additionally get the other session and participant.

import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";
import type {
  ClaimAttempt,
  ContradictionNote,
} from "@/lib/api/read/sessionCompletion";

const OUTCOME_LABEL: Record<string, string> = {
  accepted: "Accepted",
  rejected: "Not accepted",
  already_awarded: "Accepted · already awarded",
  contradiction: "Another session's flag",
  rate_limited: "Too many attempts",
};

type ClaimsSectionProps = {
  claims: ClaimAttempt[];
  contradictions: ContradictionNote[];
};

export function ClaimsSection({ claims, contradictions }: ClaimsSectionProps) {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Attempts" count={claims.length} />
      </PanelHeader>
      <PanelBody className="space-y-3">
        {claims.length === 0 ? (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            No attempts were made in this session.
          </p>
        ) : (
          claims.map((c) => (
            <div
              key={c.id}
              className="rounded-sm border border-comp-line bg-comp-panel-alt px-3 py-2.5"
            >
              <div className="flex items-baseline justify-between gap-3">
                <span
                  className={
                    "font-comp-mono text-[11px] uppercase tracking-wide " +
                    (c.outcome === "accepted" || c.outcome === "already_awarded"
                      ? "text-comp-signal"
                      : c.outcome === "contradiction"
                        ? "text-comp-telemetry"
                        : "text-comp-text-dim")
                  }
                >
                  {OUTCOME_LABEL[c.outcome] ?? c.outcome}
                  {c.anchor_name && <> · {c.anchor_name}</>}
                </span>
                <span className="font-comp-mono text-[10px] text-comp-text-faint">
                  {new Date(c.created_at).toLocaleTimeString()}
                </span>
              </div>
              <p className="mt-1 break-all font-comp-mono text-xs text-comp-text">
                {c.value_text}
              </p>
              {c.reason && (
                <p className="mt-1 text-xs text-comp-text-dim">{c.reason}</p>
              )}
              {c.proof_text && (
                <p className="mt-1 text-xs text-comp-text-dim">
                  Note: {c.proof_text}
                </p>
              )}
            </div>
          ))
        )}

        {contradictions.map((n) => (
          <p
            key={n.claim_id}
            className="border-l-2 border-comp-telemetry pl-3 text-xs text-comp-text-dim"
          >
            {n.message}
            {n.flag_owner_session_id && (
              <span className="mt-1 block font-comp-mono text-[10px] text-comp-text-faint">
                Issued to session {n.flag_owner_session_id}
                {n.flag_owner_participant_id &&
                  ` (participant ${n.flag_owner_participant_id})`}
              </span>
            )}
          </p>
        ))}
      </PanelBody>
    </Panel>
  );
}
