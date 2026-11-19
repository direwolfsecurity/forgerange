"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import type { SessionCompletion } from "@/lib/api/read/sessionCompletion";
import { canReadSessionCompletion } from "@/lib/capabilities/sessions";
import { CompletionTimeline, Panel, PanelBody, SectionHead } from "@/components/competition";
import { IntentSection } from "./_components/IntentSection";
import { ResponseSection } from "./_components/ResponseSection";
import { NetworkSection } from "./_components/NetworkSection";
import { ClaimsSection } from "./_components/ClaimsSection";
import {
  ActualStatePlaceholder,
  DeepMetricsPlaceholder,
  ExplainThisPlaceholder,
} from "./_components/PlaceholderSections";

export default function SessionCompletionPage() {
  const params = useParams();
  const sessionId =
    typeof params.sessionId === "string" ? params.sessionId : undefined;

  const { capabilities } = useAppShell();

  const [completion, setCompletion] = useState<SessionCompletion | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    if (!sessionId) return;
    setLoading(true);
    setError(null);

    try {
      const data = await api.getSessionCompletion(sessionId);
      setCompletion(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load session");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [sessionId]);

  if (!canReadSessionCompletion(capabilities)) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-16">
        <p className="font-comp-mono text-sm text-comp-text-faint">
          You don&apos;t have access to view this session.
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-8 px-6 py-10">
      <div>
        <span className="font-comp-mono text-xs uppercase tracking-[0.2em] text-comp-text-faint">
          Session completion
        </span>
        <h1 className="mt-2 font-comp-display text-3xl font-semibold text-comp-text">
          {sessionId}
        </h1>
        {completion && (
          <p className="mt-1 font-comp-mono text-xs text-comp-text-dim">
            state: {completion.state}
          </p>
        )}
      </div>

      {loading && (
        <p className="font-comp-mono text-xs text-comp-text-faint">Loading…</p>
      )}
      {error && (
        <p className="font-comp-mono text-xs text-comp-signal">{error}</p>
      )}

      {completion && (
        <>
          {/* Timeline is the hero — it goes first and gets a bare panel,
              not competing with the section grid below. */}
          <Panel>
            <PanelBody>
              <SectionHead label="Timeline" className="mb-5" />
              <CompletionTimeline markers={completion.timeline} />
            </PanelBody>
          </Panel>

          <div className="grid gap-6 md:grid-cols-2">
            <IntentSection intent={completion.intent} />
            <ResponseSection
              responseText={completion.response_text}
              capturedAt={completion.response_captured_at}
            />
          </div>

          <ClaimsSection
            claims={completion.claims ?? []}
            contradictions={completion.contradictions ?? []}
          />

          <NetworkSection flows={completion.network} />

          <div className="grid gap-6 md:grid-cols-3">
            <ActualStatePlaceholder />
            <DeepMetricsPlaceholder />
            <ExplainThisPlaceholder />
          </div>
        </>
      )}
    </div>
  );
}
