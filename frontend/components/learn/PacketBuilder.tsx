"use client";

// The packet builder. Each puzzle shows a packet (a SYN, a ping, an ARP
// request ...) and the student builds the reply: drag values from that
// packet or from the value tray into the boxes (or click a value, then a
// box, or just type), set the TCP flags, pick choices. Some puzzles also
// make the student pick the layers. Two tries per puzzle: after a wrong
// first try the wrong boxes are marked; a hint or a second try is worth
// half. When a puzzle closes it shows the right packet and why.
// Every try has new addresses, ports and numbers.
//
// Drag and drop uses plain pointer events, so it works with a mouse, a pen
// or a finger, with no extra package.

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Lightbulb, Plus, RotateCcw, X } from "lucide-react";

import { api } from "@/lib/api";
import type {
  BuilderFieldDef,
  BuilderLayerDef,
  BuilderPuzzle,
  LearnPackDetail,
  PacketBuilder as Builder,
  ShownPacket,
} from "@/lib/api/learn";
import { Panel, PanelBody } from "@/components/competition";
import { cn } from "@/lib/utils";
import { PackCredits } from "./PackCredits";

function clean(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

const PLACEHOLDER: Record<string, string> = {
  mac: "drop or type a MAC",
  ip: "drop or type an IP",
  number: "drop or type a number",
  text: "drop or type a name",
};

/** Flags and choices are picked in the reply, not dragged. */
const FIXED_KINDS = new Set(["tcp.flags", "eth.type", "ip.proto", "icmp.type", "arp.op", "dns.qr"]);

type Draft = { layers: string[]; values: Record<string, string> };

// ------------------------------------------------------------ drag and drop

type Drag = { value: string; x: number; y: number; moved: boolean };

/** Pointer-event drag: a value chip follows the pointer and drops on any
 * element with data-drop="<field id>". A press that doesn't move is a click. */
function useValueDrag(onDrop: (fieldId: string, value: string) => void, onClick: (value: string) => void) {
  const [drag, setDrag] = useState<Drag | null>(null);
  const live = useRef<Drag | null>(null);
  const start = useRef<{ x: number; y: number } | null>(null);
  const active = drag !== null;

  useEffect(() => {
    if (!active) return;
    const move = (e: PointerEvent) => {
      const d = live.current;
      const s = start.current;
      if (!d || !s) return;
      const moved = d.moved || Math.hypot(e.clientX - s.x, e.clientY - s.y) > 4;
      live.current = { ...d, x: e.clientX, y: e.clientY, moved };
      setDrag(live.current);
    };
    const up = (e: PointerEvent) => {
      const d = live.current;
      live.current = null;
      setDrag(null);
      if (!d) return;
      if (d.moved) {
        const target = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>("[data-drop]");
        if (target?.dataset.drop) onDrop(target.dataset.drop, d.value);
      } else {
        onClick(d.value);
      }
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [active, onDrop, onClick]);

  const begin = (value: string) => (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    e.preventDefault();
    start.current = { x: e.clientX, y: e.clientY };
    live.current = { value, x: e.clientX, y: e.clientY, moved: false };
    setDrag(live.current);
  };
  return { drag, begin };
}

function Chip({
  value,
  picked,
  onPointerDown,
  onKeyPick,
}: {
  value: string;
  picked: boolean;
  onPointerDown: (e: React.PointerEvent) => void;
  onKeyPick: () => void;
}) {
  return (
    <button
      type="button"
      onPointerDown={onPointerDown}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onKeyPick();
        }
      }}
      aria-pressed={picked}
      title="Drag into a box, or click it and then a box"
      className={cn(
        "touch-none select-none rounded-sm border px-2 py-1 font-mono text-xs cursor-grab",
        picked
          ? "border-comp-signal bg-comp-signal text-comp-base"
          : "border-comp-line-strong bg-comp-panel-alt text-comp-text hover:border-comp-telemetry",
      )}
    >
      {value}
    </button>
  );
}

// ------------------------------------------------------------ packets

function GivenPacket({
  packet,
  index,
  chip,
}: {
  packet: ShownPacket;
  index: number;
  chip: (value: string) => React.ReactNode;
}) {
  return (
    <div className="space-y-2">
      <p className="text-xs text-comp-text-dim">{packet.label || `Packet ${index + 1}`}</p>
      {packet.layers.map((layer) => (
        <div key={layer.key} className="overflow-hidden rounded-sm border border-comp-line">
          <div className="bg-comp-panel-alt px-3 py-1 text-xs font-semibold text-comp-telemetry">{layer.name}</div>
          {layer.fields.map((f) => (
            <div key={f.id} className="flex items-center justify-between gap-2 border-t border-comp-line px-3 py-1">
              <span className="text-xs text-comp-text-dim">{f.label}</span>
              {FIXED_KINDS.has(f.id) ? (
                <span className="font-mono text-xs">{f.value}</span>
              ) : (
                chip(f.value)
              )}
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

function FieldBox({
  def,
  value,
  shown,
  wrong,
  disabled,
  picked,
  onChange,
  onPlace,
}: {
  def: BuilderFieldDef;
  value: string;
  shown: string | undefined;
  wrong: boolean;
  disabled: boolean;
  picked: string | null;
  onChange: (v: string) => void;
  onPlace: () => void;
}) {
  const ring = wrong ? "border-destructive ring-1 ring-destructive" : "border-comp-line-strong";
  if (shown !== undefined) {
    return <span className="px-2 font-mono text-xs text-comp-text-dim">{shown} (given)</span>;
  }
  if (def.kind === "flags") {
    const on = new Set(value ? value.split(",").map((s) => s.trim()).filter(Boolean) : []);
    return (
      <div className={cn("flex flex-wrap gap-1 rounded-sm p-0.5", wrong && "ring-1 ring-destructive")}>
        {(def.choices ?? []).map((flag) => {
          const active = on.has(flag);
          return (
            <button
              key={flag}
              type="button"
              disabled={disabled}
              aria-pressed={active}
              onClick={() => {
                const next = new Set(on);
                if (active) next.delete(flag);
                else next.add(flag);
                onChange((def.choices ?? []).filter((c) => next.has(c)).join(", "));
              }}
              className={cn(
                "rounded-sm border px-2 py-1 font-mono text-xs",
                active
                  ? "border-comp-telemetry bg-comp-telemetry text-comp-base"
                  : "border-comp-line-strong text-comp-text-dim hover:bg-comp-panel-alt",
              )}
            >
              {flag}
            </button>
          );
        })}
      </div>
    );
  }
  if (def.kind === "choice") {
    return (
      <select
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        aria-label={def.label}
        className={cn("w-48 rounded-sm border bg-comp-panel px-2 py-1 text-xs", ring)}
      >
        <option value="">Pick one</option>
        {(def.choices ?? []).map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </select>
    );
  }
  return (
    <input
      data-drop={def.id}
      value={value}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value)}
      onClick={() => {
        if (picked) onPlace();
      }}
      placeholder={def.optional ? "leave empty if none" : (PLACEHOLDER[def.kind] ?? "")}
      aria-label={def.label}
      autoComplete="off"
      spellCheck={false}
      className={cn(
        "w-48 rounded-sm border bg-comp-panel px-2 py-1 font-mono text-xs placeholder:text-comp-text-faint",
        ring,
        picked && "border-dashed border-comp-signal",
      )}
    />
  );
}

/** The right packet, with the student's own value where it was different. */
function Reveal({ puzzle, mine }: { puzzle: BuilderPuzzle; mine: Record<string, string> }) {
  if (!puzzle.reveal) return null;
  const { packet, any, why, explain } = puzzle.reveal;
  return (
    <div className="space-y-3">
      {packet.layers.map((layer) => (
        <div key={layer.key} className="overflow-hidden rounded-sm border border-comp-line">
          <div className="bg-comp-panel-alt px-3 py-1 text-xs font-semibold text-comp-telemetry">{layer.name}</div>
          {layer.fields.map((f) => {
            const theirs = mine[f.id];
            const differs = theirs !== undefined && theirs !== f.value && !any.includes(f.id);
            return (
              <div key={f.id} className="space-y-0.5 border-t border-comp-line px-3 py-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs text-comp-text-dim">
                    {f.label} <code className="text-comp-text-faint">{f.wireshark}</code>
                  </span>
                  <span className="font-mono text-xs">
                    {differs && <span className="mr-2 text-destructive line-through">{theirs}</span>}
                    {any.includes(f.id) ? `any (for example ${f.value})` : f.value}
                  </span>
                </div>
                {why[f.id] && <p className="text-xs text-comp-text-dim">{why[f.id]}</p>}
              </div>
            );
          })}
        </div>
      ))}
      <p className="whitespace-pre-wrap text-sm">{explain}</p>
    </div>
  );
}

// ------------------------------------------------------------ one puzzle

function Puzzle({
  puzzle,
  catalog,
  busy,
  note,
  onBuild,
  onHint,
}: {
  puzzle: BuilderPuzzle;
  catalog: BuilderLayerDef[];
  busy: boolean;
  note: string | null;
  onBuild: (layers: string[] | null, values: Record<string, string>) => void;
  onHint: () => void;
}) {
  const open = puzzle.state === "open";
  const [draft, setDraft] = useState<Draft>(() => ({
    layers: puzzle.last?.layers ?? puzzle.reply_layers ?? [],
    values: { ...(puzzle.last?.values ?? {}) },
  }));
  const [picked, setPicked] = useState<string | null>(null);
  const byKey = Object.fromEntries(catalog.map((l) => [l.key, l]));
  const layers = puzzle.reply_layers && !puzzle.build_layers ? puzzle.reply_layers : draft.layers;
  const marks = open ? (puzzle.last?.marks ?? {}) : {};

  const setValue = useCallback((id: string, v: string) => {
    setDraft((d) => ({ ...d, values: { ...d.values, [id]: v } }));
  }, []);
  const drop = useCallback(
    (id: string, v: string) => {
      if (open) setValue(id, v);
    },
    [open, setValue],
  );
  const click = useCallback((v: string) => setPicked((p) => (p === v ? null : v)), []);
  const { drag, begin } = useValueDrag(drop, click);

  const chip = (value: string) => (
    <Chip value={value} picked={picked === value} onPointerDown={begin(value)} onKeyPick={() => click(value)} />
  );

  const addLayer = (key: string) => setDraft((d) => (d.layers.includes(key) ? d : { ...d, layers: [...d.layers, key] }));
  const removeLayer = (key: string) => setDraft((d) => ({ ...d, layers: d.layers.filter((k) => k !== key) }));

  const submit = () => {
    const values: Record<string, string> = {};
    for (const key of layers) {
      for (const f of byKey[key]?.fields ?? []) {
        if (puzzle.shown[f.id] === undefined) values[f.id] = draft.values[f.id] ?? "";
      }
    }
    onBuild(puzzle.build_layers ? layers : null, values);
  };

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-xl font-semibold">{puzzle.title}</h2>
          <span className="text-xs text-comp-text-dim">
            {open
              ? `${puzzle.points} ${puzzle.points === 1 ? "point" : "points"} · ${puzzle.tries_left} ${puzzle.tries_left === 1 ? "try" : "tries"} left`
              : `${puzzle.earned} of ${puzzle.points}`}
          </span>
        </div>
        <p className="text-sm">{puzzle.ask}</p>
        {puzzle.hint && (
          <p className="flex items-start gap-2 text-sm text-comp-text-dim">
            <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-comp-signal" /> {puzzle.hint}
          </p>
        )}
      </div>

      {open && puzzle.tray.length > 0 && (
        <Panel className="sticky top-2 z-10">
          <PanelBody className="space-y-2">
            <h3 className="text-sm font-semibold">Value tray</h3>
            <p className="text-xs text-comp-text-dim">New values for the reply. Some are traps. You can also drag values from the packet.</p>
            <div className="flex flex-wrap gap-2">{puzzle.tray.map((v) => <span key={v}>{chip(v)}</span>)}</div>
          </PanelBody>
        </Panel>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
        <Panel>
          <PanelBody className="space-y-3">
            <h3 className="text-sm font-semibold">{puzzle.given.length > 1 ? "The packets so far" : "The packet"}</h3>
            {puzzle.given.map((p, i) => (
              <GivenPacket key={i} packet={p} index={i} chip={chip} />
            ))}
          </PanelBody>
        </Panel>

        <Panel>
          <PanelBody className="space-y-3">
            <h3 className="text-sm font-semibold">{open ? "Your reply" : "The right reply"}</h3>
            {open ? (
              <>
                {puzzle.build_layers && (
                  <div className={cn("space-y-2 rounded-sm p-1", puzzle.last && !puzzle.last.stack_ok && "ring-1 ring-destructive")}>
                    <p className="text-xs text-comp-text-dim">Add the layers this reply needs, outside first (like Wireshark shows them).</p>
                    <div className="flex flex-wrap gap-1">
                      {catalog.map((l) => (
                        <button
                          key={l.key}
                          type="button"
                          disabled={draft.layers.includes(l.key)}
                          onClick={() => addLayer(l.key)}
                          className="inline-flex items-center rounded-sm border border-comp-line-strong px-2 py-1 text-xs hover:bg-comp-panel-alt disabled:opacity-40"
                        >
                          <Plus className="mr-1 h-3 w-3" /> {l.name}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                {layers.length === 0 && <p className="text-sm text-comp-text-faint">No layers yet.</p>}
                {layers.map((key) => {
                  const layer = byKey[key];
                  if (!layer) return null;
                  return (
                    <div key={key} className="overflow-hidden rounded-sm border border-comp-line">
                      <div className="flex items-center justify-between bg-comp-panel-alt px-3 py-1">
                        <span className="text-xs font-semibold text-comp-telemetry">{layer.name}</span>
                        {puzzle.build_layers && (
                          <button
                            type="button"
                            onClick={() => removeLayer(key)}
                            aria-label={`Remove ${layer.name}`}
                            className="text-comp-text-dim hover:text-comp-text"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                      {layer.fields.map((f) => (
                        <div key={f.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-comp-line px-3 py-1">
                          <span className="text-xs text-comp-text-dim">{f.label}</span>
                          <FieldBox
                            def={f}
                            value={draft.values[f.id] ?? ""}
                            shown={puzzle.shown[f.id]}
                            wrong={marks[f.id] === false}
                            disabled={busy}
                            picked={picked}
                            onChange={(v) => setValue(f.id, v)}
                            onPlace={() => {
                              if (picked) setValue(f.id, picked);
                              setPicked(null);
                            }}
                          />
                        </div>
                      ))}
                    </div>
                  );
                })}
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    disabled={busy || layers.length === 0}
                    onClick={submit}
                    className="rounded-sm bg-comp-signal px-4 py-2 text-sm font-semibold text-comp-base disabled:opacity-50"
                  >
                    Check my reply
                  </button>
                  {puzzle.has_hint && !puzzle.hint && (
                    <button type="button" disabled={busy} onClick={onHint} className="text-sm text-comp-text-dim hover:underline">
                      Show a hint (half points)
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setDraft({ layers: puzzle.build_layers ? [] : layers, values: {} })}
                    className="text-sm text-comp-text-dim hover:underline"
                  >
                    Clear
                  </button>
                </div>
              </>
            ) : (
              <Reveal puzzle={puzzle} mine={puzzle.last?.values ?? {}} />
            )}
            {note && <p className="text-sm">{note}</p>}
          </PanelBody>
        </Panel>
      </div>

      {picked && open && (
        <p className="text-xs text-comp-text-dim">
          Picked <code className="text-comp-signal">{picked}</code>: click a box to put it there.
        </p>
      )}

      {drag && drag.moved && (
        <div
          className="pointer-events-none fixed z-50 rounded-sm border border-comp-signal bg-comp-signal px-2 py-1 font-mono text-xs text-comp-base shadow-lg"
          style={{ left: drag.x + 8, top: drag.y + 8 }}
        >
          {drag.value}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------ the page

export function PacketBuilder({ pack }: { pack: LearnPackDetail }) {
  const [builder, setBuilder] = useState<Builder | null>(null);
  const [current, setCurrent] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [stale, setStale] = useState(false);

  const firstOpen = (b: Builder) => Math.max(0, b.puzzles.findIndex((p) => p.state === "open"));

  const startNew = useCallback(async () => {
    setError(null);
    setStale(false);
    setNotes({});
    try {
      const a = await api.startLearnAttempt(pack.id);
      const b = await api.getPacketBuilder(a.id);
      setBuilder(b);
      setCurrent(0);
    } catch (err) {
      setError(clean(err, "Could not start"));
    }
  }, [pack.id]);

  // Open the student's unfinished try, or start one (once per pack).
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
      .getPacketBuilder(openAttempt)
      .then((b) => {
        setBuilder(b);
        setCurrent(firstOpen(b));
      })
      .catch((err) => {
        if (err instanceof Error && err.message.startsWith("API error 409")) setStale(true);
        else setError(clean(err, "Could not load"));
      });
  }, [packId, openAttempt, startNew]);

  const run = async (puzzleId: string, work: () => Promise<void>) => {
    setBusy(true);
    try {
      await work();
    } catch (err) {
      setNotes((n) => ({ ...n, [puzzleId]: clean(err, "Could not save") }));
    } finally {
      setBusy(false);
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
        <p className="text-sm">This activity was updated since you started it. Start a new try.</p>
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
  if (!builder) {
    return (
      <div className="max-w-3xl space-y-5 p-6">
        {header}
        {error ? <p className="text-sm text-destructive">{error}</p> : <p className="text-sm text-comp-text-dim">Loading…</p>}
      </div>
    );
  }

  const a = builder.attempt;
  const puzzle = builder.puzzles[Math.min(current, builder.puzzles.length - 1)];

  const build = (layers: string[] | null, values: Record<string, string>) =>
    run(puzzle.id, async () => {
      const r = await api.answerBuilderPuzzle(a.id, puzzle.id, layers, values);
      setNotes((n) => ({ ...n, [puzzle.id]: r.message }));
      setBuilder(r.builder);
    });
  const hint = () =>
    run(puzzle.id, async () => {
      setBuilder(await api.showBuilderHint(a.id, puzzle.id));
    });

  return (
    <div className="max-w-6xl space-y-5 p-6">
      {header}
      {builder.intro && <p className="whitespace-pre-wrap text-sm">{builder.intro}</p>}
      <p className="text-xs text-comp-text-faint">
        New addresses and numbers every try. Two tries per puzzle; a hint or a second try is worth half.
      </p>
      {error && <p className="text-sm text-destructive">{error}</p>}

      <nav className="flex flex-wrap gap-2" aria-label="Puzzles">
        {builder.puzzles.map((p, i) => (
          <button
            key={p.id}
            type="button"
            onClick={() => setCurrent(i)}
            aria-current={i === current ? "step" : undefined}
            className={cn(
              "rounded-sm border px-3 py-1.5 text-xs",
              i === current ? "border-comp-signal text-comp-text" : "border-comp-line text-comp-text-dim hover:bg-comp-panel-alt",
            )}
          >
            {i + 1}. {p.title}
            <span className="ml-2 text-comp-text-faint">
              {p.state === "right" ? "right" : p.state === "wrong" ? "missed" : p.last ? "1 try used" : ""}
            </span>
          </button>
        ))}
      </nav>

      <Puzzle
        key={`${a.id}-${puzzle.id}`}
        puzzle={puzzle}
        catalog={builder.catalog.layers}
        busy={busy}
        note={notes[puzzle.id] ?? null}
        onBuild={(layers, values) => void build(layers, values)}
        onHint={() => void hint()}
      />

      {puzzle.state !== "open" && current < builder.puzzles.length - 1 && (
        <button
          type="button"
          onClick={() => setCurrent(current + 1)}
          className="rounded-sm border border-comp-line-strong px-4 py-2 text-sm hover:bg-comp-panel-alt"
        >
          Next puzzle
        </button>
      )}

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
                <RotateCcw className="mr-2 h-4 w-4" /> Try again with new values
              </button>
              <Link href="/learn" className="rounded-sm px-4 py-2 text-sm text-comp-text-dim hover:underline">
                Back to Learn
              </Link>
            </div>
          </PanelBody>
        </Panel>
      )}
    </div>
  );
}
