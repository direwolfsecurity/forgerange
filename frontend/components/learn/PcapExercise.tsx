"use client";

// A PCAP exercise. The student downloads THEIR capture (a new one every
// try), opens it in Wireshark and answers the questions here. Each question
// has 2 tries and maybe a hint (a hint halves its points). When a question
// closes it shows the answer, why, and where it is: frame, field, a filter
// to paste into Wireshark, and the frame's bytes with the answer marked.
// "Try again" starts a new try with a new capture, so last try's answers
// don't help.

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { LearnPackDetail, PcapExercise as Exercise, PcapFrame, PcapQuestion, PcapWhere } from "@/lib/api/learn";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { PackCredits } from "./PackCredits";
import { ArrowLeft, Copy, Download, Lightbulb, RotateCcw } from "lucide-react";

function clean(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

const PLACEHOLDER: Record<PcapQuestion["kind"], string> = {
  mac: "like 00:50:56:ab:cd:ef",
  ip: "like 192.168.1.10",
  number: "a whole number",
  text: "your answer",
};

function FrameTable({ frames, mark }: { frames: PcapFrame[]; mark?: number | null }) {
  return (
    <div className="overflow-x-auto rounded-sm border border-comp-line">
      <table className="w-full text-xs font-mono">
        <thead className="bg-comp-panel-alt text-comp-text-dim">
          <tr>
            {["No.", "Time", "Source", "Destination", "Protocol", "Length", "Info"].map((h) => (
              <th key={h} className="px-2 py-1 text-left font-normal whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {frames.map((f) => (
            <tr key={f.number} className={f.number === mark ? "bg-comp-signal/15" : "border-t border-comp-line"}>
              <td className="px-2 py-1">{f.number}</td>
              <td className="px-2 py-1">{f.time.toFixed(6)}</td>
              <td className="px-2 py-1 whitespace-nowrap">{f.source}</td>
              <td className="px-2 py-1 whitespace-nowrap">{f.destination}</td>
              <td className="px-2 py-1">{f.protocol}</td>
              <td className="px-2 py-1">{f.length}</td>
              <td className="px-2 py-1 whitespace-nowrap">{f.info}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The frame's bytes, 16 to a line like Wireshark's bottom pane, with the answer's bytes marked. */
function HexDump({ hex, offset, length }: { hex: string; offset: number; length: number }) {
  const bytes = hex.match(/../g) ?? [];
  const lines: string[][] = [];
  for (let i = 0; i < bytes.length; i += 16) lines.push(bytes.slice(i, i + 16));
  return (
    <pre className="overflow-x-auto rounded-sm border border-comp-line bg-comp-panel-alt p-2 text-xs leading-5">
      {lines.map((line, row) => (
        <div key={row}>
          <span className="text-comp-text-faint">{(row * 16).toString(16).padStart(4, "0")} </span>
          {line.map((b, i) => {
            const at = row * 16 + i;
            const hit = at >= offset && at < offset + length;
            return (
              <span key={i}>
                {" "}
                <span className={hit ? "bg-comp-signal/30 text-comp-text font-semibold" : ""}>{b}</span>
              </span>
            );
          })}
        </div>
      ))}
    </pre>
  );
}

function Where({ where }: { where: PcapWhere }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-2 text-sm">
      <p className="text-comp-text-dim">
        {where.frame ? (
          <>
            Where: frame <span className="font-medium text-comp-text">{where.frame}</span>, field{" "}
            <code className="text-comp-text">{where.field}</code>
            {where.offset !== null && where.length !== null && (
              <>
                {" "}
                (bytes {where.offset} to {where.offset + where.length - 1})
              </>
            )}
          </>
        ) : where.filter ? (
          "Where: count the frames that match this filter (Wireshark shows \"Displayed\" at the bottom)."
        ) : (
          "Where: the No. of the last frame, or Statistics, Capture File Properties."
        )}
      </p>
      {where.filter ? (
        <p className="flex flex-wrap items-center gap-2">
          <span className="text-comp-text-dim">Filter:</span>
          <code className="rounded-sm bg-comp-panel-alt px-2 py-0.5 text-xs">{where.filter}</code>
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(where.filter ?? "").then(() => setCopied(true));
            }}
            className="inline-flex items-center text-xs text-comp-text-dim hover:underline"
          >
            <Copy className="mr-1 h-3 w-3" /> {copied ? "Copied" : "Copy"}
          </button>
        </p>
      ) : null}
      {where.row && <FrameTable frames={[where.row]} mark={where.row.number} />}
      {where.hex && where.offset !== null && where.length !== null && (
        <HexDump hex={where.hex} offset={where.offset} length={where.length} />
      )}
    </div>
  );
}

function Question({
  q,
  index,
  busy,
  note,
  onAnswer,
  onHint,
}: {
  q: PcapQuestion;
  index: number;
  busy: boolean;
  note: string | null;
  onAnswer: (value: string) => void;
  onHint: () => void;
}) {
  const [value, setValue] = useState("");
  const open = q.state === "open";
  return (
    <Panel>
      <PanelBody className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <p className="font-medium">
            <span className="text-comp-text-faint">{index + 1}. </span>
            {q.ask}
          </p>
          <span className="shrink-0 text-xs text-comp-text-dim">
            {open ? `${q.points} ${q.points === 1 ? "point" : "points"}` : `${q.earned} of ${q.points}`}
          </span>
        </div>

        {q.hint && (
          <p className="flex items-start gap-2 text-sm text-comp-text-dim">
            <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-comp-signal" /> {q.hint}
          </p>
        )}

        {open ? (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (value.trim()) onAnswer(value);
            }}
          >
            {q.choices.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {q.choices.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setValue(c)}
                    className={`rounded-sm border px-3 py-1.5 text-sm ${
                      value === c ? "border-comp-telemetry bg-comp-telemetry/10" : "border-comp-line-strong hover:bg-comp-panel-alt"
                    }`}
                  >
                    {c}
                  </button>
                ))}
              </div>
            ) : (
              <input
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={PLACEHOLDER[q.kind]}
                className="w-full max-w-sm rounded-sm border border-comp-line-strong bg-comp-panel px-3 py-1.5 font-mono text-sm"
                autoComplete="off"
                spellCheck={false}
              />
            )}
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy || !value.trim()}
                className="rounded-sm border border-comp-telemetry/60 px-4 py-1.5 text-sm hover:bg-comp-telemetry/10 disabled:opacity-50"
              >
                Check
              </button>
              {q.has_hint && !q.hint && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={onHint}
                  className="text-sm text-comp-text-dim hover:underline disabled:opacity-50"
                >
                  Show a hint (half points)
                </button>
              )}
              <span className="text-xs text-comp-text-faint">
                {q.tries_left} {q.tries_left === 1 ? "try" : "tries"} left
              </span>
            </div>
            {note && <p className="text-sm">{note}</p>}
            {q.given.length > 0 && (
              <p className="text-xs text-comp-text-dim">Not it: {q.given.join(", ")}</p>
            )}
          </form>
        ) : (
          q.reveal && (
            <div className="space-y-2 border-t border-comp-line pt-3">
              <p className="text-sm">
                {q.state === "right" ? (
                  <span className="font-medium text-comp-telemetry">Right.</span>
                ) : (
                  <span className="font-medium text-destructive">Not this time.</span>
                )}{" "}
                Answer: <code className="font-semibold">{q.reveal.answer}</code>
                {q.state === "wrong" && q.given.length > 0 && (
                  <span className="text-comp-text-dim"> (you said {q.given.join(", then ")})</span>
                )}
              </p>
              <p className="whitespace-pre-wrap text-sm">{q.reveal.explain}</p>
              <Where where={q.reveal.where} />
            </div>
          )
        )}
      </PanelBody>
    </Panel>
  );
}

export function PcapExercise({ pack }: { pack: LearnPackDetail }) {
  const [exercise, setExercise] = useState<Exercise | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [stale, setStale] = useState(false);

  const startNew = useCallback(async () => {
    setError(null);
    setStale(false);
    setNotes({});
    try {
      const a = await api.startLearnAttempt(pack.id);
      setExercise(await api.getPcapExercise(a.id));
    } catch (err) {
      setError(clean(err, "Could not start"));
    }
  }, [pack.id]);

  // Open the student's unfinished try, or start one. Only once per pack:
  // the page can hand us the same pack again (and React runs effects twice
  // in development), which must not start extra tries.
  const opened = useRef<string | null>(null);
  const packId = pack.id;
  const openAttempt = pack.mine.open_attempt_id;
  useEffect(() => {
    if (opened.current === packId) return;
    opened.current = packId;
    if (!openAttempt) {
      void startNew();
      return;
    }
    api
      .getPcapExercise(openAttempt)
      .then(setExercise)
      .catch((err) => {
        // 409: the activity changed since this try started.
        if (err instanceof Error && err.message.startsWith("API error 409")) setStale(true);
        else setError(clean(err, "Could not load"));
      });
  }, [packId, openAttempt, startNew]);

  const run = async (questionId: string, work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setNotes((n) => ({ ...n, [questionId]: clean(err, "Could not save") }));
    } finally {
      setBusy(false);
    }
  };

  const answer = (q: PcapQuestion, value: string) =>
    run(q.id, async () => {
      if (!exercise) return;
      const r = await api.answerPcapQuestion(exercise.attempt.id, q.id, value);
      setNotes((n) => ({ ...n, [q.id]: r.message }));
      setExercise(r.exercise);
    });

  const hint = (q: PcapQuestion) =>
    run(q.id, async () => {
      if (!exercise) return;
      setExercise(await api.showPcapHint(exercise.attempt.id, q.id));
    });

  const download = async () => {
    if (!exercise) return;
    try {
      await api.downloadPcapCapture(exercise.attempt.id, exercise.file_name);
    } catch (err) {
      setError(clean(err, "Could not download"));
    }
  };

  const header = (
    <>
      <Link href="/learn" className="inline-flex items-center text-sm text-comp-text-dim hover:underline">
        <ArrowLeft className="mr-1 h-4 w-4" /> Learn
      </Link>
      <div>
        <h1 className="text-2xl font-semibold">{pack.title}</h1>
        <p className="text-sm text-comp-text-dim">{pack.summary}</p>
        <PackCredits pack={pack} version={pack.version} className="mt-1" />
      </div>
    </>
  );

  if (stale) {
    return (
      <div className="max-w-3xl space-y-5 p-6">
        {header}
        <p className="text-sm">This activity was updated since you started it. Start a new try with a new capture.</p>
        <button
          type="button"
          onClick={() => void startNew()}
          className="inline-flex items-center rounded-sm border border-comp-line-strong px-4 py-2 text-sm hover:bg-comp-panel-alt"
        >
          <RotateCcw className="mr-2 h-4 w-4" /> Start a new try
        </button>
      </div>
    );
  }
  if (!exercise) {
    return (
      <div className="max-w-3xl space-y-5 p-6">
        {header}
        {error ? <p className="text-sm text-destructive">{error}</p> : <p className="text-sm text-comp-text-dim">Loading…</p>}
      </div>
    );
  }

  const a = exercise.attempt;
  return (
    <div className="max-w-4xl space-y-5 p-6">
      {header}

      <Panel>
        <PanelBody className="space-y-3">
          {exercise.intro && <p className="whitespace-pre-wrap text-sm">{exercise.intro}</p>}
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => void download()}
              className="inline-flex items-center rounded-sm border border-comp-telemetry/60 px-4 py-2 text-sm hover:bg-comp-telemetry/10"
            >
              <Download className="mr-2 h-4 w-4" /> Download your capture
            </button>
            <span className="text-xs text-comp-text-dim">
              {exercise.file_name} · {exercise.frame_count} frames · open it in Wireshark
            </span>
          </div>
          <p className="text-xs text-comp-text-faint">
            This capture is yours and changes every try. Two tries per question; a hint or a second try is worth half.
          </p>
        </PanelBody>
      </Panel>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {a.done && (
        <Panel>
          <PanelBody className="space-y-3 text-center">
            <p className="text-sm text-comp-text-dim">Your score</p>
            <p className="text-4xl font-semibold">{a.score}%</p>
            <p className="text-sm text-comp-text-dim">
              {a.known} of {a.total} right
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              <button
                type="button"
                onClick={() => void startNew()}
                className="inline-flex items-center rounded-sm border border-comp-line-strong px-4 py-2 text-sm hover:bg-comp-panel-alt"
              >
                <RotateCcw className="mr-2 h-4 w-4" /> Try again with a new capture
              </button>
              <Link href="/learn" className="rounded-sm px-4 py-2 text-sm text-comp-text-dim hover:underline">
                Back to Learn
              </Link>
            </div>
          </PanelBody>
        </Panel>
      )}

      <div className="space-y-3">
        {!a.done && (
          <p className="text-sm text-comp-text-dim">
            {a.seen} of {a.total} answered · {a.known} right
          </p>
        )}
        {exercise.questions.map((q, i) => (
          <Question
            key={`${a.id}-${q.id}`}
            q={q}
            index={i}
            busy={busy}
            note={notes[q.id] ?? null}
            onAnswer={(v) => void answer(q, v)}
            onHint={() => void hint(q)}
          />
        ))}
      </div>

      {a.done && exercise.frames.length > 0 && (
        <section className="space-y-2">
          <SectionHead label="The whole capture" count={exercise.frames.length} />
          <FrameTable frames={exercise.frames} />
        </section>
      )}
    </div>
  );
}
