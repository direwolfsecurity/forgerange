// frontend/app/(authed)/sessions/[sessionId]/_components/ResponseSection.tsx
//
// The player's verbatim response — evidence, never compared to a golden
// string. Rendered byte-for-byte: whitespace and casing preserved
// (white-space: pre-wrap), nothing trimmed or normalized in this layer
// either. No pass/fail UI anywhere near it.

import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";

type ResponseSectionProps = {
  responseText?: string | null;
  capturedAt?: string | null;
};

export function ResponseSection({ responseText, capturedAt }: ResponseSectionProps) {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Response" />
      </PanelHeader>
      <PanelBody>
        {responseText == null ? (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            No response was captured for this session.
          </p>
        ) : (
          <>
            <pre className="whitespace-pre-wrap break-words rounded-sm border border-comp-line bg-comp-panel-alt px-3 py-2.5 font-comp-mono text-sm text-comp-text">
              {responseText}
            </pre>
            {capturedAt && (
              <p className="mt-2 font-comp-mono text-[10px] text-comp-text-faint">
                captured {new Date(capturedAt).toLocaleTimeString()}
              </p>
            )}
          </>
        )}
      </PanelBody>
    </Panel>
  );
}
