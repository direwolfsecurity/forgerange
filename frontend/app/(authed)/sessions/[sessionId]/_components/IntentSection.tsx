// frontend/app/(authed)/sessions/[sessionId]/_components/IntentSection.tsx
//
// "What was asked and what correct looks like" — the authored anchor intent
// for this experience. `awarded` is shown as a fact (a hold-green tick),
// never as a pass/fail badge — the anchor's own name/description carries
// the meaning, this section doesn't judge.

import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";
import type { IntentAnchor } from "@/lib/api/read/sessionCompletion";

type IntentSectionProps = {
  intent: IntentAnchor[];
};

export function IntentSection({ intent }: IntentSectionProps) {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Intent" count={intent.length} />
      </PanelHeader>
      <PanelBody className="space-y-3">
        {intent.length === 0 ? (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            No authored anchors for this experience.
          </p>
        ) : (
          intent.map((anchor) => (
            <div
              key={anchor.anchor_id}
              className="flex items-start gap-3 rounded-sm border border-comp-line bg-comp-panel-alt px-3 py-2.5"
            >
              <span
                className={
                  "mt-0.5 h-2 w-2 shrink-0 rounded-full " +
                  (anchor.awarded
                    ? "bg-comp-signal"
                    : anchor.previously_earned
                      ? "bg-comp-signal/50"
                      : "bg-comp-line-strong")
                }
                aria-hidden="true"
                title={anchor.awarded ? "Satisfied" : "Not satisfied"}
              />
              <div className="min-w-0">
                <div className="font-comp-display text-sm text-comp-text">
                  {anchor.anchor_name}
                </div>
                {anchor.reveal_reason && (
                  <p className="mt-1 border-l-2 border-comp-line-strong pl-2 text-xs text-comp-text-dim">
                    Hidden until now. {anchor.reveal_reason}
                  </p>
                )}
                {anchor.anchor_description && (
                  <p className="mt-1 text-xs text-comp-text-dim">
                    {anchor.anchor_description}
                  </p>
                )}
                <div className="mt-1 font-comp-mono text-[10px] text-comp-text-faint">
                  {anchor.anchor_key}
                  {anchor.anchor_version !== undefined && <> · v{anchor.anchor_version}</>}
                  {anchor.retired && <> (since replaced)</>}
                  {anchor.awarded && anchor.awarded_at && (
                    <> · satisfied {new Date(anchor.awarded_at).toLocaleTimeString()}</>
                  )}
                  {anchor.previously_earned && (
                    <> · earned in an earlier session</>
                  )}
                </div>
              </div>
            </div>
          ))
        )}
      </PanelBody>
    </Panel>
  );
}
