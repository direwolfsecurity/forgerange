"use client";

// One Learn activity. PCAP exercises have their own player
// (components/learn/PcapExercise.tsx); the rest of this file is the flash card player.
//
// The flash card player. Flip a card (click or Space), then say whether you
// knew it: "Got it" (→ or K) or "Not yet" (← or J). Each answer is saved as
// you go, so you can leave and continue later. Score = cards you knew out of
// all cards. Done = every card answered. Then go again as often as you like.

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { api } from "@/lib/api";
import type { CardAnswer, FlashCard, LearnAttempt, LearnPackDetail } from "@/lib/api/learn";
import { Panel, PanelBody } from "@/components/competition";
import { PackCredits } from "@/components/learn/PackCredits";
import { PcapExercise } from "@/components/learn/PcapExercise";
import { NetmapExercise } from "@/components/learn/NetmapExercise";
import { PacketBuilder } from "@/components/learn/PacketBuilder";
import { ArrowLeft, RotateCcw, Shuffle } from "lucide-react";

function shuffled<T>(list: T[]): T[] {
  const out = [...list];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

function Face({ card, back }: { card: FlashCard; back: boolean }) {
  return (
    <div className="flex min-h-64 flex-col items-center justify-center gap-4 p-6 text-center">
      {!back && card.image && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={card.image} alt={card.image_alt ?? ""} className="max-h-48 max-w-full object-contain" />
      )}
      <p className={`whitespace-pre-wrap ${back ? "text-lg" : "text-xl font-medium"}`}>{back ? card.back : card.front}</p>
      {!back && card.hint && <p className="text-sm text-comp-text-dim">Hint: {card.hint}</p>}
    </div>
  );
}

export default function FlashCardPlayer() {
  const packId = useParams().packId as string;

  const [pack, setPack] = useState<LearnPackDetail | null>(null);
  const [attempt, setAttempt] = useState<LearnAttempt | null>(null);
  const [order, setOrder] = useState<string[]>([]);
  const [flipped, setFlipped] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shuffle, setShuffle] = useState(true);

  const cardsById = useMemo(() => new Map((pack?.cards ?? []).map((c) => [c.id, c])), [pack]);

  const begin = useCallback(
    async (p: LearnPackDetail, resumeId: string | null, mix: boolean) => {
      setError(null);
      try {
        const a = resumeId ? await api.getLearnAttempt(resumeId) : await api.startLearnAttempt(p.id);
        const left = p.cards.map((c) => c.id).filter((id) => !(id in a.answers));
        setAttempt(a);
        setOrder(mix ? shuffled(left) : left);
        setFlipped(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not start");
      }
    },
    [],
  );

  useEffect(() => {
    api
      .getLearnPack(packId)
      .then((p) => {
        setPack(p);
        if (p.type === "flashcards") void begin(p, p.mine.open_attempt_id, true);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the cards"));
  }, [packId, begin]);

  const current = order.length ? cardsById.get(order[0]) : undefined;

  const answer = useCallback(
    async (value: CardAnswer) => {
      if (!attempt || !current || saving) return;
      setSaving(true);
      try {
        const next = await api.saveLearnAnswers(attempt.id, { [current.id]: value });
        setAttempt(next);
        setOrder((o) => o.slice(1));
        setFlipped(false);
      } catch (err) {
        setError(err instanceof Error ? err.message.replace(/^API error \d+: /, "") : "Could not save");
      } finally {
        setSaving(false);
      }
    },
    [attempt, current, saving],
  );

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (!current || (e.target as HTMLElement)?.tagName === "INPUT") return;
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        setFlipped((f) => !f);
      } else if (flipped && (e.key === "ArrowRight" || e.key === "k")) {
        void answer("known");
      } else if (flipped && (e.key === "ArrowLeft" || e.key === "j")) {
        void answer("again");
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [current, flipped, answer]);

  if (error && !pack) return <div className="p-6 text-sm text-destructive">{error}</div>;
  if (pack && pack.type === "pcap") return <PcapExercise pack={pack} />;
  if (pack && pack.type === "netmap") return <NetmapExercise pack={pack} />;
  if (pack && pack.type === "packets") return <PacketBuilder pack={pack} />;
  if (!pack || !attempt) return <div className="p-6 text-sm text-comp-text-dim">Loading…</div>;

  const total = pack.cards.length;
  const answered = Object.keys(attempt.answers).length;
  const missed = pack.cards.filter((c) => attempt.answers[c.id] === "again");

  return (
    <div className="p-6 space-y-5 max-w-3xl">
      <Link href="/learn" className="inline-flex items-center text-sm text-comp-text-dim hover:underline">
        <ArrowLeft className="w-4 h-4 mr-1" /> Learn
      </Link>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{pack.title}</h1>
          <p className="text-sm text-comp-text-dim">{pack.summary}</p>
          <PackCredits pack={pack} version={pack.version} className="mt-1" />
        </div>
        {!attempt.done && (
          <p className="text-sm text-comp-text-dim">
            {answered} of {total} · knew {attempt.known}
          </p>
        )}
      </div>

      <div className="h-1 w-full rounded-sm bg-comp-panel-alt">
        <div className="h-1 rounded-sm bg-comp-telemetry" style={{ width: `${total ? (100 * answered) / total : 0}%` }} />
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {attempt.done ? (
        <Panel>
          <PanelBody className="space-y-4">
            <div className="text-center space-y-1 py-4">
              <p className="text-sm text-comp-text-dim">You knew</p>
              <p className="text-4xl font-semibold">
                {attempt.known} of {attempt.total}
              </p>
              <p className="text-comp-text-dim">{attempt.score}%</p>
            </div>
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                onClick={() => void begin(pack, null, shuffle)}
                className="inline-flex items-center rounded-sm border border-comp-line-strong px-4 py-2 text-sm hover:bg-comp-panel-alt"
              >
                <RotateCcw className="w-4 h-4 mr-2" /> Go again
              </button>
              <Link href="/learn" className="rounded-sm px-4 py-2 text-sm text-comp-text-dim hover:underline">
                Back to Learn
              </Link>
            </div>
            {missed.length > 0 && (
              <div className="space-y-2">
                <p className="text-sm font-medium">Worth another look ({missed.length})</p>
                <ul className="space-y-2">
                  {missed.map((c) => (
                    <li key={c.id} className="rounded-sm border border-comp-line px-3 py-2 text-sm">
                      <p className="font-medium whitespace-pre-wrap">{c.front}</p>
                      <p className="text-comp-text-dim whitespace-pre-wrap">{c.back}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </PanelBody>
        </Panel>
      ) : current ? (
        <>
          <button
            type="button"
            onClick={() => setFlipped((f) => !f)}
            className="block w-full rounded-sm border border-comp-line bg-comp-panel text-left hover:border-comp-line-strong"
            aria-label={flipped ? "Show the question" : "Show the answer"}
          >
            <p className="px-4 pt-3 text-xs uppercase tracking-wide text-comp-text-faint">{flipped ? "Answer" : "Question"}</p>
            <Face card={current} back={flipped} />
          </button>
          {flipped ? (
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                disabled={saving}
                onClick={() => void answer("again")}
                className="rounded-sm border border-comp-line-strong px-4 py-3 text-sm hover:bg-comp-panel-alt disabled:opacity-50"
              >
                Not yet <span className="text-comp-text-faint">(←)</span>
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void answer("known")}
                className="rounded-sm border border-comp-telemetry/60 px-4 py-3 text-sm hover:bg-comp-telemetry/10 disabled:opacity-50"
              >
                Got it <span className="text-comp-text-faint">(→)</span>
              </button>
            </div>
          ) : (
            <p className="text-center text-sm text-comp-text-dim">Think of the answer, then click the card or press Space.</p>
          )}
          <label className="flex items-center gap-2 text-xs text-comp-text-dim">
            <input
              type="checkbox"
              checked={shuffle}
              onChange={(e) => {
                setShuffle(e.target.checked);
                setOrder((o) => (e.target.checked ? shuffled(o) : pack.cards.map((c) => c.id).filter((id) => o.includes(id))));
              }}
            />
            <Shuffle className="w-3 h-3" /> Shuffle
          </label>
        </>
      ) : (
        <p className="text-sm text-comp-text-dim">Saving…</p>
      )}
    </div>
  );
}
