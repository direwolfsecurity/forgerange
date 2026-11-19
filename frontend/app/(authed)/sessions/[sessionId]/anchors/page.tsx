"use client";

// The one player page for anchors (PROVISIONAL; docs/anchor_play_slice_plan.md).
// Prompt / Claim / Proof: read what is asked, submit a claim, see what the
// platform made of it. Deliberately thin and disposable: the API is what the
// Labs port (R3) keeps; this page is replaced there.
//
// Design rules: no green (green is territory), no hex (teams/territory only),
// an award is marked in the signal colour. Nothing here ever sees the answer
// key, a flag or a rule.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import type { ClaimResult, PlayAnchor } from "@/lib/api/play";
import { Button } from "@/components/ui/button";
import { Panel, PanelBody, PanelHeader, SectionHead } from "@/components/competition";

const OUTCOME_TONE: Record<string, string> = {
  accepted: "text-comp-signal",
  already_awarded: "text-comp-text-dim",
  rejected: "text-comp-text-dim",
  contradiction: "text-comp-telemetry",
  rate_limited: "text-comp-telemetry",
};

function ResultLine({ result }: { result: ClaimResult | null }) {
  if (!result) return null;
  return (
    <p
      role="status"
      className={`mt-2 font-comp-mono text-xs ${OUTCOME_TONE[result.outcome] ?? ""}`}
    >
      {result.reason}
      {result.awarded && " Awarded."}
    </p>
  );
}

const inputClass =
  "w-full rounded-sm border border-comp-line bg-comp-base px-3 py-2 font-comp-mono text-sm text-comp-text placeholder:text-comp-text-faint focus:border-comp-line-strong focus:outline-none";

export default function PlayAnchorsPage() {
  const params = useParams();
  const sessionId =
    typeof params.sessionId === "string" ? params.sessionId : undefined;

  const [anchors, setAnchors] = useState<PlayAnchor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // One draft + result per anchor; the general flag box uses the key "flag".
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [proofs, setProofs] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, ClaimResult | null>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!sessionId) return;
    try {
      setAnchors(await api.listPlayAnchors(sessionId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load anchors");
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function submit(slot: string, anchorId: string | null) {
    if (!sessionId || !(drafts[slot] ?? "").trim()) return;
    setBusy(slot);
    setError(null);
    try {
      const result = await api.submitClaim(sessionId, {
        value: drafts[slot],
        anchor_id: anchorId,
        proof: (proofs[slot] ?? "").trim() || null,
      });
      setResults((r) => ({ ...r, [slot]: result }));
      setDrafts((d) => ({ ...d, [slot]: "" }));
      await load();
    } catch (err) {
      // 429 and 409 arrive here with the backend's own message.
      setResults((r) => ({ ...r, [slot]: null }));
      setError(err instanceof Error ? err.message : "Submit failed");
    } finally {
      setBusy(null);
    }
  }

  const flagAnchors = anchors.filter((a) => a.claim_type === "flag");
  const flagRemaining = flagAnchors.length
    ? Math.min(...flagAnchors.map((a) => a.attempts_remaining))
    : null;

  return (
    <div className="mx-auto max-w-3xl space-y-8 px-6 py-10">
      <div>
        <span className="font-comp-mono text-xs uppercase tracking-[0.2em] text-comp-text-faint">
          Objectives
        </span>
        <h1 className="mt-2 font-comp-display text-3xl font-semibold text-comp-text">
          What is asked of you
        </h1>
        <p className="mt-2 text-sm text-comp-text-dim">
          Every attempt is kept as evidence. Wrong answers are not penalties.
        </p>
      </div>

      {loading && (
        <p className="font-comp-mono text-xs text-comp-text-faint">Loading…</p>
      )}
      {error && <p className="font-comp-mono text-xs text-comp-signal">{error}</p>}

      <Panel>
        <PanelHeader>
          <SectionHead label="Submit a flag" />
        </PanelHeader>
        <PanelBody>
          <p className="mb-3 text-xs text-comp-text-dim">
            Found a flag in your environment? Submit it here. You do not need
            to say which objective it belongs to.
            {flagRemaining !== null && ` ${flagRemaining} attempts left.`}
          </p>
          <div className="space-y-2">
            <input
              className={inputClass}
              placeholder="FR{…}"
              value={drafts.flag ?? ""}
              maxLength={500}
              onChange={(e) => setDrafts((d) => ({ ...d, flag: e.target.value }))}
              aria-label="Flag"
            />
            <input
              className={inputClass}
              placeholder="Proof or notes (optional; never required)"
              value={proofs.flag ?? ""}
              maxLength={2000}
              onChange={(e) => setProofs((p) => ({ ...p, flag: e.target.value }))}
              aria-label="Proof"
            />
            <Button
              onClick={() => void submit("flag", null)}
              disabled={busy !== null || !(drafts.flag ?? "").trim()}
            >
              Submit flag
            </Button>
          </div>
          <ResultLine result={results.flag ?? null} />
        </PanelBody>
      </Panel>

      <div className="space-y-4">
        <SectionHead label="Objectives" count={anchors.length} />
        {!loading && anchors.length === 0 && (
          <p className="font-comp-mono text-xs text-comp-text-faint">
            Nothing listed yet. Some objectives are found, not listed.
          </p>
        )}
        {anchors.map((a) => {
          const slot = a.anchor_id;
          return (
            <Panel key={a.anchor_id}>
              <PanelBody>
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <div className="font-comp-display text-base text-comp-text">
                      {a.name}
                    </div>
                    {a.prompt && (
                      <p className="mt-1 text-sm text-comp-text-dim">{a.prompt}</p>
                    )}
                  </div>
                  <span
                    className={
                      "shrink-0 font-comp-mono text-[11px] uppercase tracking-wide " +
                      (a.status === "open"
                        ? "text-comp-text-faint"
                        : "text-comp-signal")
                    }
                  >
                    {a.status === "awarded"
                      ? "Awarded"
                      : a.status === "previously_earned"
                        ? "Earned before"
                        : a.claim_type === "observed"
                          ? "Observed"
                          : "Open"}
                  </span>
                </div>

                {a.revealed && a.reveal_reason && (
                  <p className="mt-3 border-l-2 border-comp-line-strong pl-3 text-xs text-comp-text-dim">
                    Hidden until now. {a.reveal_reason}
                  </p>
                )}

                {a.status === "previously_earned" && (
                  <p className="mt-3 font-comp-mono text-xs text-comp-text-dim">
                    You earned this in an earlier session
                    {a.awarded_at && ` (${new Date(a.awarded_at).toLocaleDateString()})`}.
                    It stays awarded once; a correct answer here is still recorded.
                  </p>
                )}

                {a.claim_type === "observed" && a.status === "open" && (
                  <p className="mt-3 font-comp-mono text-xs text-comp-text-faint">
                    Nothing to submit. This is recognised from what you do.
                  </p>
                )}

                {a.claim_type === "flag" && a.status !== "awarded" && (
                  <p className="mt-3 font-comp-mono text-xs text-comp-text-faint">
                    Find the flag and submit it above.
                  </p>
                )}

                {a.claim_type === "answer" && a.status !== "awarded" && (
                  <div className="mt-3 space-y-2">
                    <input
                      className={inputClass}
                      placeholder="Your answer"
                      value={drafts[slot] ?? ""}
                      maxLength={500}
                      onChange={(e) =>
                        setDrafts((d) => ({ ...d, [slot]: e.target.value }))
                      }
                      aria-label={`Answer for ${a.name}`}
                    />
                    <input
                      className={inputClass}
                      placeholder="Proof or notes (optional; never required)"
                      value={proofs[slot] ?? ""}
                      maxLength={2000}
                      onChange={(e) =>
                        setProofs((p) => ({ ...p, [slot]: e.target.value }))
                      }
                      aria-label={`Proof for ${a.name}`}
                    />
                    <div className="flex items-center gap-3">
                      <Button
                        onClick={() => void submit(slot, a.anchor_id)}
                        disabled={busy !== null || !(drafts[slot] ?? "").trim() || a.attempts_remaining === 0}
                      >
                        Submit
                      </Button>
                      <span className="font-comp-mono text-[11px] text-comp-text-faint">
                        {a.attempts_remaining} attempts left
                      </span>
                    </div>
                    <ResultLine result={results[slot] ?? null} />
                  </div>
                )}
              </PanelBody>
            </Panel>
          );
        })}
      </div>

      <p className="font-comp-mono text-xs text-comp-text-faint">
        <Link href={`/sessions/${sessionId}`} className="underline">
          Completion view: your attempts, awards and notes
        </Link>
      </p>
    </div>
  );
}
