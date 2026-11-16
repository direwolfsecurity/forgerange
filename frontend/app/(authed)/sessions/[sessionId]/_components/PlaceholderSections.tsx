// frontend/app/(authed)/sessions/[sessionId]/_components/PlaceholderSections.tsx
//
// Three clearly-labeled stubs, wired later:
// - Actual state: the service-check-as-evidence-source recipe doesn't exist yet.
// - Deep Metrics: a link OUT to Grafana/LRS, deliberately never embedded here —
//   this is the local-vs-LRS seam enforced at the UI, not just in code.
// - Explain This: the future AI framing layer. Framing never judges/scores;
//   not wired this slice.

import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";

export function ActualStatePlaceholder() {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Actual state" />
      </PanelHeader>
      <PanelBody>
        <p className="font-comp-mono text-xs text-comp-text-faint">
          Not yet available — the actual service-state check (was the target
          service really up?) isn&apos;t built yet.
        </p>
      </PanelBody>
    </Panel>
  );
}

export function DeepMetricsPlaceholder() {
  const grafanaUrl = process.env.NEXT_PUBLIC_GRAFANA_URL;

  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Deep metrics" />
      </PanelHeader>
      <PanelBody>
        {grafanaUrl ? (
          <a
            href={grafanaUrl}
            target="_blank"
            rel="noreferrer"
            className="font-comp-mono text-xs text-comp-telemetry underline underline-offset-2"
          >
            Open population analysis in Grafana ↗
          </a>
        ) : (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            Not configured — deep, cross-cohort metrics live in Grafana/LRS,
            never embedded here.
          </p>
        )}
      </PanelBody>
    </Panel>
  );
}

export function ExplainThisPlaceholder() {
  return (
    <Panel>
      <PanelHeader>
        <SectionHead label="Explain this" />
      </PanelHeader>
      <PanelBody>
        <button
          type="button"
          disabled
          className="cursor-not-allowed rounded-sm border border-comp-line px-3 py-1.5 font-comp-mono text-xs uppercase tracking-wide text-comp-text-faint"
        >
          Coming soon
        </button>
        <p className="mt-2 font-comp-mono text-[10px] text-comp-text-faint">
          A future narration layer for this evidence — it will never judge or
          score; the raw evidence above stays visible underneath.
        </p>
      </PanelBody>
    </Panel>
  );
}
