"use client";

// A network map exercise. Two modes, chosen by the pack:
//
// - read:  a map of a small network with new addresses every try. Students
//          answer questions about it by typing, picking a choice, or
//          clicking a device on the map. 2 tries per question; a hint or a
//          second try is worth half. A closed question shows the answer and why.
// - build: students drag parts onto the map and click two devices to run a
//          cable. "Check" marks every goal met or not; there are a few
//          checks per try. When the try is done they see a working answer.

import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import Link from "next/link";
import { ArrowLeft, Lightbulb, MousePointerClick, RotateCcw } from "lucide-react";

import { api } from "@/lib/api";
import type {
  LearnPackDetail,
  MapBoard,
  MapDevice,
  MapGoal,
  MapQuestion,
  NetmapExercise as Exercise,
} from "@/lib/api/learn";
import { Panel, PanelBody } from "@/components/competition";
import { PackCredits } from "./PackCredits";
import { CELL, DeviceIcon, MAP_FOOT, NetworkMap, type DeviceMark } from "./NetworkMap";

function clean(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message.replace(/^API error \d+: /, "") : fallback;
}

const PLACEHOLDER: Record<MapQuestion["kind"], string> = {
  ip: "like 192.168.1.10",
  cidr: "like 192.168.1.0/24",
  number: "a whole number",
  text: "your answer",
  device: "",
};

const BUTTON = "rounded-sm border px-4 py-2 text-sm disabled:opacity-50";
const PRIMARY = `${BUTTON} border-comp-telemetry/60 hover:bg-comp-telemetry/10`;
const PLAIN = `${BUTTON} border-comp-line-strong hover:bg-comp-panel-alt`;

function points(n: number): string {
  return `${n} ${n === 1 ? "point" : "points"}`;
}

// ------------------------------------------------------------ read: one question

function Question({
  q,
  index,
  busy,
  note,
  picking,
  onAnswer,
  onHint,
  onPick,
}: {
  q: MapQuestion;
  index: number;
  busy: boolean;
  note: string | null;
  picking: boolean;
  onAnswer: (value: string) => void;
  onHint: () => void;
  onPick: () => void;
}) {
  const [value, setValue] = useState("");
  const open = q.state === "open";
  return (
    <Panel>
      <PanelBody className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <p className="text-sm">
            <span className="mr-2 text-comp-text-faint">{index + 1}.</span>
            {q.ask}
          </p>
          <span className="shrink-0 text-xs text-comp-text-faint">
            {open ? points(q.points) : `${q.earned} of ${q.points}`}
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
            {q.kind === "device" ? (
              <button type="button" disabled={busy} onClick={onPick}
                      className={`${picking ? "border-comp-signal bg-comp-signal/10" : "border-comp-line-strong hover:bg-comp-panel-alt"} ${BUTTON} inline-flex items-center`}>
                <MousePointerClick className="mr-2 h-4 w-4" />
                {picking ? "Now click a device on the map" : "Answer on the map"}
              </button>
            ) : q.choices.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {q.choices.map((c) => (
                  <button key={c} type="button" disabled={busy} onClick={() => onAnswer(c)} className={PLAIN}>
                    {c}
                  </button>
                ))}
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                <input
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                  placeholder={PLACEHOLDER[q.kind]}
                  inputMode={q.kind === "number" ? "numeric" : "decimal"}
                  className="w-full max-w-xs rounded-sm border border-comp-line-strong bg-comp-panel px-3 py-2 font-mono text-sm"
                  autoComplete="off"
                  spellCheck={false}
                />
                <button type="submit" disabled={busy || !value.trim()} className={PRIMARY}>
                  Check
                </button>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-3">
              {q.has_hint && !q.hint && (
                <button type="button" disabled={busy} onClick={onHint}
                        className="text-sm text-comp-text-dim hover:underline disabled:opacity-50">
                  Show a hint (half points)
                </button>
              )}
              <span className="text-xs text-comp-text-faint">
                {q.tries_left} {q.tries_left === 1 ? "try" : "tries"} left
              </span>
            </div>
            {note && <p className="text-sm">{note}</p>}
            {q.given.length > 0 && <p className="text-xs text-comp-text-dim">Not it: {q.given.join(", ")}</p>}
          </form>
        ) : (
          <div className="space-y-2 border-t border-comp-line pt-3">
            <p className="text-sm">
              {q.state === "right" ? (
                <span className="font-medium text-comp-telemetry">Right.</span>
              ) : (
                <span className="font-medium text-destructive">Not this time.</span>
              )}{" "}
              Answer: <code className="font-semibold">{q.answer}</code>
              {q.state === "wrong" && q.given.length > 0 && (
                <span className="text-comp-text-dim"> (you said {q.given.join(", then ")})</span>
              )}
            </p>
            {q.explain && <p className="whitespace-pre-wrap text-sm">{q.explain}</p>}
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}

function ReadMap({
  exercise,
  busy,
  notes,
  onAnswer,
  onHint,
}: {
  exercise: Exercise;
  busy: boolean;
  notes: Record<string, string>;
  onAnswer: (q: MapQuestion, value: string) => void;
  onHint: (q: MapQuestion) => void;
}) {
  const [picking, setPicking] = useState<string | null>(null);
  const [shown, setShown] = useState<string | null>(null);
  const marks: Record<string, DeviceMark> = {};
  if (shown) marks[shown] = { ring: "answer" };
  const pickQ = exercise.questions.find((q) => q.id === picking && q.state === "open");

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="xl:sticky xl:top-4 xl:self-start">
        <Panel>
          <PanelBody className="p-2">
            <NetworkMap
              cols={exercise.cols}
              rows={exercise.rows}
              zones={exercise.zones}
              devices={exercise.devices}
              links={exercise.links}
              marks={marks}
              cursor={pickQ ? "pointer" : "default"}
              label="Network map"
              onDeviceClick={(id) => {
                if (!pickQ || busy) return;
                setPicking(null);
                onAnswer(pickQ, id);
              }}
            />
          </PanelBody>
        </Panel>
        <p className="mt-2 text-xs text-comp-text-faint">
          The ringed device is you. Addresses change every try.
        </p>
      </div>
      <div className="space-y-3">
        {exercise.questions.map((q, i) => (
          <div
            key={`${exercise.attempt.id}-${q.id}`}
            onMouseEnter={() => setShown(q.answer_device)}
            onMouseLeave={() => setShown(null)}
          >
            <Question
              q={q}
              index={i}
              busy={busy}
              note={notes[q.id] ?? null}
              picking={picking === q.id}
              onAnswer={(v) => onAnswer(q, v)}
              onHint={() => onHint(q)}
              onPick={() => setPicking(picking === q.id ? null : q.id)}
            />
          </div>
        ))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------ build

type Drag = { id: string; fromTray: boolean; moved: boolean; x: number; y: number; startX: number; startY: number };

function Goal({ g, done, busy, onHint }: { g: MapGoal; done: boolean; busy: boolean; onHint: () => void }) {
  const mark = g.met === null ? "·" : g.met ? "✓" : "✗";
  const color = g.met === null ? "text-comp-text-faint" : g.met ? "text-comp-telemetry" : "text-comp-signal";
  return (
    <li className="grid grid-cols-[1.5rem_minmax(0,1fr)_auto] gap-2 border-t border-comp-line py-2 first:border-t-0">
      <span className={`font-comp-mono text-center font-semibold ${color}`} aria-label={g.met ? "met" : "not met"}>
        {mark}
      </span>
      <div className="space-y-1 text-sm">
        <p>{g.text}</p>
        {g.hint && (
          <p className="flex items-start gap-2 text-comp-text-dim">
            <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-comp-signal" /> {g.hint}
          </p>
        )}
        {!done && g.has_hint && !g.hint && !g.met && (
          <button type="button" disabled={busy} onClick={onHint}
                  className="text-xs text-comp-text-dim hover:underline disabled:opacity-50">
            Hint (half points)
          </button>
        )}
      </div>
      <span className="text-xs text-comp-text-faint">{done ? `${g.earned} of ${g.points}` : points(g.points)}</span>
    </li>
  );
}

function boardFrom(exercise: Exercise): MapBoard {
  const at: MapBoard["at"] = {};
  for (const d of exercise.devices) if (!d.fixed && d.at) at[d.id] = d.at;
  return { at, links: exercise.links };
}

function BuildMap({
  exercise,
  busy,
  onSave,
  onCheck,
  onHint,
}: {
  exercise: Exercise;
  busy: boolean;
  onSave: (board: MapBoard) => void;
  onCheck: (board: MapBoard) => void;
  onHint: (goal: MapGoal) => void;
}) {
  const done = exercise.attempt.done;
  const [board, setBoard] = useState<MapBoard>(() => boardFrom(exercise));
  const [pick, setPick] = useState<string | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const dragRef = useRef<Drag | null>(null); // the latest drag, for the pointer handlers
  const [showSolution, setShowSolution] = useState(false);
  const svg = useRef<SVGSVGElement | null>(null);
  const tray = useRef<HTMLDivElement | null>(null);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Keep work in progress on the server (no check used), a moment after each change.
  const change = (next: MapBoard) => {
    setBoard(next);
    if (saveTimer.current) clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(() => onSave(next), 800);
  };
  useEffect(() => () => {
    if (saveTimer.current) clearTimeout(saveTimer.current);
  }, []);

  const shown = showSolution && exercise.solution ? exercise.solution : board;
  const fixedAt = new Map(exercise.devices.filter((d) => d.fixed && d.at).map((d) => [d.id, d.at!]));
  const devices: MapDevice[] = exercise.devices.map((d) => (d.fixed ? d : { ...d, at: shown.at[d.id] ?? null }));
  const inTray = exercise.devices.filter((d) => !d.fixed && !board.at[d.id]);

  const cellAt = (clientX: number, clientY: number): [number, number] | null => {
    const r = svg.current?.getBoundingClientRect();
    if (!r || clientX < r.left || clientX > r.right || clientY < r.top || clientY > r.bottom) return null;
    const col = Math.floor(((clientX - r.left) / r.width) * exercise.cols);
    const row = Math.floor(((clientY - r.top) / r.height) * (exercise.rows * CELL + MAP_FOOT) / CELL);
    return [Math.min(exercise.cols - 1, col), Math.min(exercise.rows - 1, row)];
  };
  const taken = (cell: [number, number], except: string) =>
    [...fixedAt.entries(), ...Object.entries(board.at)].some(
      ([id, at]) => id !== except && at[0] === cell[0] && at[1] === cell[1],
    );
  const overTray = (x: number, y: number) => {
    const r = tray.current?.getBoundingClientRect();
    return !!r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  };

  const startDrag = (id: string, fromTray: boolean, e: ReactPointerEvent) => {
    if (done || busy) return;
    e.preventDefault();
    const d = { id, fromTray, moved: fromTray, x: e.clientX, y: e.clientY, startX: e.clientX, startY: e.clientY };
    dragRef.current = d;
    setDrag(d);
  };

  useEffect(() => {
    if (!drag) return;
    const move = (e: PointerEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const next = { ...d, x: e.clientX, y: e.clientY,
                     moved: d.moved || Math.hypot(e.clientX - d.startX, e.clientY - d.startY) > 6 };
      dragRef.current = next;
      setDrag(next);
    };
    const up = (e: PointerEvent) => {
      const d = dragRef.current;
      dragRef.current = null;
      setDrag(null);
      if (!d) return;
      if (!d.moved) {
        // A click: pick a device, then another to cable them (or unpick).
        if (!pick) setPick(d.id);
        else if (pick === d.id) setPick(null);
        else {
          const exists = board.links.some(([a, b]) => (a === pick && b === d.id) || (a === d.id && b === pick));
          if (!exists) change({ ...board, links: [...board.links, [pick, d.id]] });
          setPick(null);
        }
        return;
      }
      if (!d.fromTray && overTray(e.clientX, e.clientY)) {
        const at = { ...board.at };
        delete at[d.id];
        change({ at, links: board.links.filter(([a, b]) => a !== d.id && b !== d.id) });
        return;
      }
      const cell = cellAt(e.clientX, e.clientY);
      if (cell && !taken(cell, d.id)) change({ ...board, at: { ...board.at, [d.id]: cell } });
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up, { once: true });
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [drag?.id, drag?.fromTray, board, pick]);

  const marks: Record<string, DeviceMark> = {};
  if (pick) marks[pick] = { ring: "pick" };
  if (drag?.moved && !drag.fromTray) marks[drag.id] = { dim: true };
  const dragged = drag?.moved ? exercise.devices.find((d) => d.id === drag.id) : null;
  const goalsMet = exercise.goals.filter((g) => g.met).length;
  const left = exercise.checks_max - exercise.checks;

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="space-y-2">
        <Panel>
          <PanelBody className="p-2">
            <NetworkMap
              cols={exercise.cols}
              rows={exercise.rows}
              zones={exercise.zones}
              devices={devices}
              links={shown.links}
              marks={marks}
              cursor={done ? "default" : "grab"}
              svgRef={svg}
              label="Build area"
              onDevicePointerDown={done ? undefined : (id, e) => startDrag(id, false, e)}
              onLinkClick={done ? undefined : (i) => change({ ...board, links: board.links.filter((_, j) => j !== i) })}
            />
          </PanelBody>
        </Panel>
        {!done && (
          <>
            <div ref={tray} className="flex min-h-14 flex-wrap gap-2 rounded-sm border border-dashed border-comp-line-strong p-2">
              {inTray.length === 0 && <span className="self-center text-xs text-comp-text-faint">Every part is on the map.</span>}
              {inTray.map((d) => (
                <div
                  key={d.id}
                  onPointerDown={(e) => startDrag(d.id, true, e)}
                  className="flex cursor-grab touch-none items-center gap-2 rounded-sm border border-comp-line-strong bg-comp-panel-alt px-3 py-1.5 text-sm"
                >
                  <svg width={36} height={28} viewBox="-26 -20 52 40" aria-hidden="true">
                    <DeviceIcon kind={d.kind} />
                  </svg>
                  {d.name}
                </div>
              ))}
            </div>
            <p className="text-xs text-comp-text-faint">
              Drag parts onto the map. Click one device, then another, to run a cable; click a cable to remove it.
              Drag a device back to the tray to take it off.
            </p>
          </>
        )}
        {done && exercise.solution && (
          <button type="button" onClick={() => setShowSolution((s) => !s)} className={PLAIN}>
            {showSolution ? "Show my network" : "Show a working answer"}
          </button>
        )}
      </div>

      <div className="space-y-3">
        <Panel>
          <PanelBody className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-comp-display text-lg font-semibold">Goals</h2>
              <span className="text-xs text-comp-text-faint">
                {exercise.checks > 0 ? `${goalsMet} of ${exercise.goals.length} met · ` : ""}
                {done ? "done" : `${left} ${left === 1 ? "check" : "checks"} left`}
              </span>
            </div>
            <ul>
              {exercise.goals.map((g) => (
                <Goal key={g.id} g={g} done={done} busy={busy} onHint={() => onHint(g)} />
              ))}
            </ul>
            {!done && (
              <button type="button" disabled={busy} onClick={() => onCheck(board)} className={PRIMARY}>
                Check my network
              </button>
            )}
            {exercise.explain && <p className="whitespace-pre-wrap border-t border-comp-line pt-3 text-sm">{exercise.explain}</p>}
          </PanelBody>
        </Panel>
      </div>

      {dragged && drag && (
        <div className="pointer-events-none fixed z-50 opacity-85" style={{ left: drag.x - CELL / 2, top: drag.y - CELL / 2 }}>
          <svg width={CELL} height={CELL} viewBox={`${-CELL / 2} ${-CELL / 2} ${CELL} ${CELL}`} aria-hidden="true">
            <DeviceIcon kind={dragged.kind} />
          </svg>
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------ the page

export function NetmapExercise({ pack }: { pack: LearnPackDetail }) {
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
      setExercise(await api.getNetmap(a.id));
    } catch (err) {
      setError(clean(err, "Could not start"));
    }
  }, [pack.id]);

  // Open the unfinished try, or start one: once per pack (see PcapExercise).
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
      .getNetmap(openAttempt)
      .then(setExercise)
      .catch((err) => {
        if (err instanceof Error && err.message.startsWith("API error 409")) setStale(true);
        else setError(clean(err, "Could not load"));
      });
  }, [packId, openAttempt, startNew]);

  const run = async (key: string, work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      if (key) setNotes((n) => ({ ...n, [key]: clean(err, "Could not save") }));
      else setError(clean(err, "Could not save"));
    } finally {
      setBusy(false);
    }
  };
  const id = exercise?.attempt.id ?? "";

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

  if (stale || !exercise) {
    return (
      <div className="max-w-3xl space-y-5 p-6">
        {header}
        {stale ? (
          <>
            <p className="text-sm">This activity was updated since you started it. Start a new try.</p>
            <button type="button" onClick={() => void startNew()} className={`${PLAIN} inline-flex items-center`}>
              <RotateCcw className="mr-2 h-4 w-4" /> Start a new try
            </button>
          </>
        ) : error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : (
          <p className="text-sm text-comp-text-dim">Loading…</p>
        )}
      </div>
    );
  }

  const a = exercise.attempt;
  const read = exercise.mode === "read";
  return (
    <div className="max-w-7xl space-y-5 p-6">
      {header}
      {exercise.intro && <p className="max-w-3xl whitespace-pre-wrap text-sm">{exercise.intro}</p>}
      <p className="text-xs text-comp-text-faint">
        {read
          ? "Two tries per question; a hint or a second try is worth half."
          : "Goals met on your first check with no hint get full points; later ones, or after a hint, get half."}
      </p>
      {error && <p className="text-sm text-destructive">{error}</p>}

      {a.done && (
        <Panel>
          <PanelBody className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-sm text-comp-text-dim">Your score</p>
              <p className="text-4xl font-semibold">{a.score}%</p>
              <p className="text-sm text-comp-text-dim">
                {a.known} of {a.total} {read ? "right" : "goals met"}
              </p>
            </div>
            <button type="button" onClick={() => void startNew()} className={`${PLAIN} inline-flex items-center`}>
              <RotateCcw className="mr-2 h-4 w-4" /> {read ? "Try again with a new map" : "Build it again"}
            </button>
          </PanelBody>
        </Panel>
      )}

      {read ? (
        <ReadMap
          exercise={exercise}
          busy={busy}
          notes={notes}
          onAnswer={(q, value) =>
            void run(q.id, async () => {
              const r = await api.answerNetmapQuestion(id, q.id, value);
              setNotes((n) => ({ ...n, [q.id]: r.message }));
              setExercise(r.exercise);
            })
          }
          onHint={(q) => void run(q.id, async () => setExercise(await api.showNetmapHint(id, q.id)))}
        />
      ) : (
        <BuildMap
          key={a.id}
          exercise={exercise}
          busy={busy}
          onSave={(board) => {
            // Quietly: a failed save only matters if the check fails too.
            api.saveNetmapBoard(id, board).catch(() => undefined);
          }}
          onCheck={(board) => void run("", async () => setExercise(await api.checkNetmapBoard(id, board)))}
          onHint={(g) => void run("", async () => setExercise(await api.showNetmapHint(id, g.id)))}
        />
      )}
    </div>
  );
}
