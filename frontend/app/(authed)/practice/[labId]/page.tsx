"use client";

// One Practice lab: what it is, the machines you get, and its instructions at the level you pick.
//
// The level sets two things: the instructions and what you are up against. The tasks and questions stay
// the same. Novice shows the exact command and what you should see; Competent gives the goal and a hint
// button (half that task's points); Expert gives only the lab's objective. Labs that opt in also move the
// service to another port from Competent, and add a firewall and other machines at Expert, where the
// target's address is not shown. (Levels 2 and 4 are gone; old results still name them.)
//
// Play starts the lab on a practice server (one lab at a time). While it runs, the page becomes one
// workspace: the tasks on the left (drag the edge to resize, or hide them), Kali on the right, and the
// clock, +30 min and Stop across the top. Pop out moves Kali to its own window (for a second screen) and
// gives the tasks the whole page; closing that window or Bring back puts Kali back. The level is fixed
// at the one the lab was started at.
//
// While the lab runs, each question has a Check button (Enter works too): right answers lock with their
// points, wrong ones can be tried again as often as you like. A task's Hint shows its hint text and halves
// the points of that task's questions not answered yet. The score is on the top bar.

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft, Check, Clock, ExternalLink, Flag, Lightbulb, Monitor, PanelLeftClose, PanelLeftOpen, Play, Server, Trophy,
} from "lucide-react";

import { api } from "@/lib/api";
import { LEVEL_LABEL } from "@/lib/api/learn";
import { RUN_ACTIVE, type LabTask, type PracticeLabDetail, type PracticeRun } from "@/lib/api/practice";
import { Panel, PanelBody } from "@/components/competition";
import { PackCredits } from "@/components/learn/PackCredits";
import { RunBar } from "@/components/practice/RunBar";
import { KaliConsole } from "@/components/practice/KaliConsole";
import { SolveProfileCard } from "@/components/practice/SolveProfileCard";
import { StopLabButton } from "@/components/practice/StopLabButton";
import { clock, useRun } from "@/components/practice/useRun";
import { cn } from "@/lib/utils";

export default function PracticeLabPage() {
  return (
    <Suspense fallback={<p className="p-6 text-sm text-comp-text-dim">Loading…</p>}>
      <PracticeLab />
    </Suspense>
  );
}

function pickLevel(raw: string | null): number {
  const n = Number(raw);
  return [1, 3, 5].includes(n) ? n : 1;
}

function PracticeLab() {
  const labId = useParams().labId as string;
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const pickedLevel = pickLevel(params.get("level"));

  const [lab, setLab] = useState<PracticeLabDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { run, setRun, loaded, secondsLeft } = useRun();
  const [starting, setStarting] = useState(false);
  const [playError, setPlayError] = useState<string | null>(null);

  const going = run && RUN_ACTIVE.includes(run.state) ? run : null;
  const here = run && run.lab_id === labId ? run : null;
  // While this lab is going, its instructions are the level it was started at.
  const level = going && going.lab_id === labId ? going.level : pickedLevel;

  async function play() {
    setStarting(true);
    setPlayError(null);
    try {
      setRun(await api.playPracticeLab(labId, level));
    } catch (err) {
      setPlayError(err instanceof Error ? err.message : "Could not start the lab");
    } finally {
      setStarting(false);
    }
  }

  useEffect(() => {
    let live = true;
    api
      .getPracticeLab(labId, level)
      .then((l) => live && setLab(l))
      .catch((err) => live && setError(err instanceof Error ? err.message : "Could not load the lab"));
    return () => {
      live = false;
    };
  }, [labId, level]);

  function choose(n: number) {
    router.replace(`${pathname}?level=${n}`, { scroll: false });
  }

  if (error && !lab) return <div className="p-6 text-sm text-destructive">{error}</div>;
  if (!lab) return <div className="p-6 text-sm text-comp-text-dim">Loading…</div>;

  if (here && here.state === "running") {
    return <Workspace lab={lab} run={here} secondsLeft={secondsLeft} onChange={setRun} />;
  }

  return (
    <div className="max-w-4xl space-y-6 p-6">
      <Link href="/practice" className="inline-flex items-center text-sm text-comp-text-dim hover:underline">
        <ArrowLeft className="mr-1 h-4 w-4" /> Practice
      </Link>

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{lab.title}</h1>
          <p className="text-sm text-comp-text-dim">{lab.summary}</p>
          <p className="mt-1 text-xs text-comp-text-faint">
            {lab.tasks} {lab.tasks === 1 ? "task" : "tasks"} · {lab.total_points} points · {lab.minutes} min ·{" "}
            {LEVEL_LABEL[lab.level] ?? lab.level}
          </p>
          <PackCredits pack={lab} version={lab.version} className="mt-1" />
        </div>
        {!going && (
          <div className="flex flex-col items-end gap-1">
            <button
              type="button"
              disabled={!loaded || starting}
              onClick={() => void play()}
              className="inline-flex items-center gap-2 rounded-sm border border-comp-line-strong px-4 py-2 text-sm font-semibold hover:bg-comp-panel-alt disabled:opacity-60"
            >
              <Play className="h-4 w-4" aria-hidden /> Play at {lab.level_name}
            </button>
            <span className="text-xs text-comp-text-faint">
              {playError ?? `${lab.minutes} min to work, one lab at a time. Stop removes the machines.`}
            </span>
          </div>
        )}
      </div>

      {here && (going || here.failed) && <RunBar run={here} secondsLeft={secondsLeft} onChange={setRun} />}
      {!going && <MyResults lab={lab} refreshKey={here?.state ?? ""} />}
      {going && going.lab_id !== labId && (
        <p className="text-sm text-comp-text-dim">
          You have another lab going: <Link className="underline" href={`/practice/${going.lab_id}`}>{going.title}</Link>.
          Stop it there to play this one.
        </p>
      )}

      {/* Level picker (fixed while this lab is going) */}
      {going && going.lab_id === labId ? (
        <p className="text-sm text-comp-text-dim">
          Level: <span className="font-semibold text-comp-text">{going.level_name}</span> (set when you pressed Play)
        </p>
      ) : (
      <section aria-label="Your level" className="space-y-2">
        <h2 className="text-sm font-semibold">Your level</h2>
        <div className="flex flex-wrap gap-1" role="radiogroup" aria-label="Level">
          {lab.levels.map((l) => (
            <button
              key={l.level}
              type="button"
              role="radio"
              aria-checked={l.level === level}
              onClick={() => choose(l.level)}
              className={cn(
                "rounded-sm border px-3 py-1.5 text-sm transition",
                l.level === level
                  ? "border-comp-text bg-comp-panel-alt font-semibold text-comp-text"
                  : "border-comp-line text-comp-text-dim hover:border-comp-line-strong hover:text-comp-text",
              )}
            >
              {l.name}
              {l.hints && <Lightbulb className="ml-1 inline h-3.5 w-3.5 text-comp-text-faint" aria-label="hints" />}
            </button>
          ))}
        </div>
        <p className="text-xs text-comp-text-faint">{LEVEL_HELP[level]}</p>
        {lab.environment && <p className="text-xs text-comp-text-dim">{lab.environment}</p>}
      </section>
      )}

      <LabBrief lab={lab} />
      <LabTasks lab={lab} />
    </div>
  );
}

function LabBrief({ lab }: { lab: PracticeLabDetail }) {
  return (
    <Panel>
      <PanelBody className="space-y-4">
        {lab.objective && (
          <div>
            <h2 className="text-sm font-semibold">Objective</h2>
            <p className="mt-1 whitespace-pre-wrap">{lab.objective}</p>
          </div>
        )}
        {lab.intro && <p className="whitespace-pre-wrap text-sm text-comp-text-dim">{lab.intro}</p>}
        {lab.environment && <p className="text-sm text-comp-text-dim">{lab.environment}</p>}
        <div>
          <h2 className="text-sm font-semibold">Your machines</h2>
          <ul className="mt-1 space-y-1 text-sm">
            {lab.lab_machines.map((m) => (
              <li key={m.id} className="flex items-center gap-2">
                {m.role === "attacker" ? (
                  <Monitor className="h-4 w-4 text-comp-text-faint" aria-hidden />
                ) : (
                  <Server className="h-4 w-4 text-comp-text-faint" aria-hidden />
                )}
                <span className="font-comp-mono">{m.ip ?? "address not given"}</span>
                <span className="text-comp-text-dim">
                  {m.role === "attacker" ? `${m.id} (yours: you work from here)` : m.id === "target" ? "target" : `${m.id} (target)`}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </PanelBody>
    </Panel>
  );
}

function LabTasks({
  lab,
  run,
  onRun,
}: {
  lab: PracticeLabDetail;
  /** The running lab: questions can be answered and hints taken. */
  run?: PracticeRun;
  onRun?: (run: PracticeRun) => void;
}) {
  return (
    <ol className="space-y-4">
      {lab.lab_tasks.map((task, i) => (
        <TaskCard key={task.id} task={task} index={i + 1} run={run} onRun={onRun} />
      ))}
    </ol>
  );
}

const TASKS_WIDTH_KEY = "practice.tasksWidth";
const MIN_TASKS = 300;
const MIN_KALI = 360;

function savedWidth(): number {
  if (typeof window === "undefined") return 440;
  const n = Number(window.localStorage.getItem(TASKS_WIDTH_KEY));
  return Number.isFinite(n) && n >= MIN_TASKS ? n : 440;
}

/** The running lab on one screen: tasks | Kali, with the run's controls on top. */
function Workspace({
  lab,
  run,
  secondsLeft,
  onChange,
}: {
  lab: PracticeLabDetail;
  run: PracticeRun;
  secondsLeft: number | null;
  onChange: (run: PracticeRun) => void;
}) {
  const rowRef = useRef<HTMLDivElement>(null);
  const popupRef = useRef<Window | null>(null);
  const [width, setWidth] = useState(savedWidth);
  const [showTasks, setShowTasks] = useState(true);
  const [popped, setPopped] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function extend() {
    onChange(await api.extendPracticeRun(run.id));
  }

  function popOut() {
    const win = window.open(`/practice/runs/${run.id}/console`, `kali-${run.id}`, "popup,width=1280,height=820");
    if (!win) {
      setNotice("Your browser blocked the window. Allow pop-ups for this site, then try again.");
      return;
    }
    setNotice(null);
    popupRef.current = win;
    setPopped(true);
  }

  const bringBack = useCallback(() => {
    popupRef.current?.close();
    popupRef.current = null;
    setPopped(false);
  }, []);

  // Closing the Kali window brings Kali back here.
  useEffect(() => {
    if (!popped) return;
    const timer = window.setInterval(() => {
      if (!popupRef.current || popupRef.current.closed) {
        popupRef.current = null;
        setPopped(false);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [popped]);

  // Drag the edge between the tasks and Kali.
  function startDrag(e: React.PointerEvent<HTMLDivElement>) {
    const row = rowRef.current;
    if (!row) return;
    e.preventDefault();
    const handle = e.currentTarget;
    handle.setPointerCapture(e.pointerId);
    const left = row.getBoundingClientRect().left;
    const max = row.clientWidth - MIN_KALI;
    let next = width;
    function move(ev: PointerEvent) {
      next = Math.round(Math.min(Math.max(ev.clientX - left, MIN_TASKS), Math.max(max, MIN_TASKS)));
      setWidth(next);
    }
    function up() {
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", up);
      window.localStorage.setItem(TASKS_WIDTH_KEY, String(next));
    }
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", up);
  }

  const tasksFull = popped;
  return (
    <div className="-m-4 flex h-[calc(100%+2rem)] min-h-0 flex-col">
      {/* The run's controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-comp-line px-4 py-2 text-sm">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/practice" className="text-comp-text-dim hover:underline" title="Back to Practice (your lab keeps running)">
            <ArrowLeft className="h-4 w-4" aria-label="Practice" />
          </Link>
          <span className="truncate font-semibold">{lab.title}</span>
          <span className="text-comp-text-dim">{run.level_name}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 font-comp-mono" title="Your score" aria-live="polite">
            <Trophy className="h-4 w-4 text-comp-text-faint" aria-hidden /> {run.score} / {run.total_points}
          </span>
          <span className="inline-flex items-center gap-1 font-comp-mono" title="Time left">
            <Clock className="h-4 w-4 text-comp-text-faint" aria-hidden /> {clock(secondsLeft)}
          </span>
          {run.can_extend && (
            <button type="button" onClick={() => void extend()}
              className="rounded-sm border border-comp-line px-3 py-1 hover:border-comp-line-strong">
              +30 min
            </button>
          )}
          {!popped && (
            <button type="button" onClick={() => setShowTasks((v) => !v)}
              className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-3 py-1 hover:border-comp-line-strong">
              {showTasks ? <PanelLeftClose className="h-4 w-4" aria-hidden /> : <PanelLeftOpen className="h-4 w-4" aria-hidden />}
              {showTasks ? "Hide tasks" : "Show tasks"}
            </button>
          )}
          {popped ? (
            <button type="button" onClick={bringBack}
              className="inline-flex items-center gap-1 rounded-sm border border-comp-line-strong px-3 py-1 font-semibold hover:bg-comp-panel-alt">
              <Monitor className="h-4 w-4" aria-hidden /> Bring Kali back
            </button>
          ) : (
            <button type="button" onClick={popOut}
              className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-3 py-1 hover:border-comp-line-strong"
              title="Kali in its own window, for a second screen">
              <ExternalLink className="h-4 w-4" aria-hidden /> Pop out Kali
            </button>
          )}
          <StopLabButton
            run={run}
            onChange={onChange}
            className="inline-flex items-center gap-1 rounded-sm border border-comp-line px-3 py-1 hover:border-comp-line-strong"
          />
        </div>
        {notice && <p className="w-full text-xs text-comp-signal">{notice}</p>}
      </div>

      <div ref={rowRef} className="flex min-h-0 flex-1">
        {(showTasks || tasksFull) && (
          <aside
            aria-label="Tasks"
            style={tasksFull ? undefined : { width, maxWidth: `calc(100% - ${MIN_KALI}px)` }}
            className={cn("min-h-0 shrink-0 overflow-y-auto", tasksFull ? "flex-1" : "border-r border-comp-line")}
          >
            <div className={cn("space-y-4 p-4", tasksFull && "mx-auto max-w-4xl")}>
              {tasksFull && (
                <p className="text-sm text-comp-text-dim">
                  Kali is in its own window. Close it, or press Bring Kali back, to have it here again.
                </p>
              )}
              {run.done && (
                <Panel>
                  <PanelBody className="flex items-center gap-2 text-sm">
                    <Trophy className="h-4 w-4 text-comp-telemetry" aria-hidden />
                    Every question right: {run.score} of {run.total_points} points. Stop the lab when you are finished.
                  </PanelBody>
                </Panel>
              )}
              <LabBrief lab={lab} />
              <LabTasks lab={lab} run={run} onRun={onChange} />
            </div>
          </aside>
        )}
        {showTasks && !tasksFull && (
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Drag to resize the tasks"
            onPointerDown={startDrag}
            className="w-1.5 shrink-0 cursor-col-resize bg-comp-line hover:bg-comp-line-strong"
          />
        )}
        {!popped && (
          <KaliConsole
            runId={run.id}
            running
            className="min-w-0 flex-1"
          />
        )}
      </div>
    </div>
  );
}

const LEVEL_HELP: Record<number, string> = {
  1: "Novice: every step tells you the tool, the exact command and what you should see.",
  3: "Competent: each step gives the goal. You pick the tool, and a hint names one.",
  5: "Expert: just the lab's objective and the questions. No hints.",
};

function TaskCard({
  task,
  index,
  run,
  onRun,
}: {
  task: LabTask;
  index: number;
  run?: PracticeRun;
  onRun?: (run: PracticeRun) => void;
}) {
  const t = task.text;
  const live = run?.state === "running";
  const hint = run?.hints?.[task.id];
  const [hintBusy, setHintBusy] = useState(false);
  const [hintError, setHintError] = useState<string | null>(null);

  async function showHint() {
    if (!run || !onRun) return;
    const open = task.questions.filter((q) => !run.answers?.[q.id]?.correct);
    if (open.length > 0 && !window.confirm("Show the hint? This task's unanswered questions will be worth half their points.")) {
      return;
    }
    setHintBusy(true);
    setHintError(null);
    try {
      await api.takePracticeHint(run.id, task.id);
      onRun(await api.getPracticeRun(run.id));
    } catch (err) {
      setHintError(err instanceof Error ? err.message : "Could not show the hint");
    } finally {
      setHintBusy(false);
    }
  }

  return (
    <li>
      <Panel>
        <PanelBody className="space-y-3">
          <h3 className="font-semibold">
            <span className="mr-2 font-comp-mono text-xs text-comp-text-faint">{index}</span>
            {task.title ?? `Questions, part ${index}`}
          </h3>
          {t.goal && <p className="whitespace-pre-wrap">{t.goal}</p>}
          {t.tool && <p className="text-sm text-comp-text-dim">{t.tool}</p>}
          {t.do && (
            <div>
              <p className="text-xs uppercase tracking-wider text-comp-text-faint">Run</p>
              <pre className="mt-1 overflow-x-auto rounded-sm border border-comp-line bg-comp-base px-3 py-2 font-comp-mono text-sm">
                {t.do}
              </pre>
            </div>
          )}
          {t.expect && (
            <p className="text-sm text-comp-text-dim">
              <span className="text-comp-text-faint">You should see: </span>
              {t.expect}
            </p>
          )}
          {hint ? (
            <p className="flex items-start gap-1.5 rounded-sm border border-comp-line bg-comp-base px-3 py-2 text-sm">
              <Lightbulb className="mt-0.5 h-3.5 w-3.5 shrink-0 text-comp-signal" aria-hidden />
              <span className="whitespace-pre-wrap">{hint}</span>
            </p>
          ) : (
            task.hint_available && (
              <button
                type="button"
                disabled={!live || hintBusy}
                onClick={() => void showHint()}
                className={cn(
                  "inline-flex items-center gap-1 text-xs",
                  live ? "text-comp-text-dim hover:text-comp-text hover:underline" : "text-comp-text-faint",
                )}
                title={live ? "Show this task's hint" : "Hints open when your lab is running"}
              >
                <Lightbulb className="h-3.5 w-3.5" aria-hidden /> Hint (costs half of this task&apos;s points)
              </button>
            )
          )}
          {hintError && <p className="text-xs text-comp-signal">{hintError}</p>}
          <ul className="space-y-3 border-t border-comp-line pt-3">
            {task.questions.map((q) => (
              <QuestionRow
                key={q.id}
                question={q}
                halved={!!hint}
                run={live ? run : undefined}
                state={run?.answers?.[q.id]}
                onRun={onRun}
              />
            ))}
          </ul>
        </PanelBody>
      </Panel>
    </li>
  );
}

function QuestionRow({
  question: q,
  halved,
  run,
  state,
  onRun,
}: {
  question: LabTask["questions"][number];
  halved: boolean;
  /** Set only while the lab runs. */
  run?: PracticeRun;
  state?: { correct: boolean; tries: number; points: number };
  onRun?: (run: PracticeRun) => void;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [wrong, setWrong] = useState<string | null>(null);
  const right = !!state?.correct;
  const worth = halved && !right ? Math.ceil(q.points / 2) : q.points;

  async function check(e?: React.FormEvent) {
    e?.preventDefault();
    if (!run || !onRun || !text.trim() || busy) return;
    setBusy(true);
    setWrong(null);
    try {
      const res = await api.answerPracticeQuestion(run.id, q.id, text);
      if (res.correct) setText("");
      else setWrong(res.tries === 1 ? "Not right. Try again." : `Not right. Try again (${res.tries} tries so far).`);
      onRun(await api.getPracticeRun(run.id));
    } catch (err) {
      setWrong(err instanceof Error ? err.message : "Could not check the answer");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="space-y-1">
      <div className="flex items-start justify-between gap-3 text-sm">
        <span>{q.ask}</span>
        <span className="whitespace-nowrap font-comp-mono text-xs text-comp-text-faint">
          {right ? `${state?.points} of ${q.points} pts` : halved ? (
            <>
              <s>{q.points}</s> {worth} pts
            </>
          ) : (
            `${q.points} pts`
          )}
        </span>
      </div>
      {right ? (
        <p className="inline-flex items-center gap-1.5 text-sm font-semibold text-comp-telemetry" role="status">
          <Check className="h-4 w-4" aria-hidden /> Right
          {state && state.tries > 1 && (
            <span className="font-normal text-comp-text-faint">({state.tries} tries)</span>
          )}
        </p>
      ) : (
        <form className="flex items-center gap-2" onSubmit={(e) => void check(e)}>
          {q.kind === "flag" && <Flag className="h-4 w-4 shrink-0 text-comp-text-faint" aria-hidden />}
          <input
            disabled={!run || busy}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setWrong(null);
            }}
            maxLength={200}
            placeholder={q.kind === "flag" ? "DW{…}" : "Your answer"}
            aria-label={q.ask}
            aria-invalid={!!wrong}
            className={cn(
              "w-full max-w-sm rounded-sm border bg-comp-panel px-2 py-1 text-sm",
              wrong ? "border-comp-signal" : "border-comp-line",
              !run && "opacity-60",
            )}
          />
          {run && (
            <button
              type="submit"
              disabled={busy || !text.trim()}
              className="rounded-sm border border-comp-line px-3 py-1 text-sm hover:border-comp-line-strong disabled:opacity-50"
            >
              Check
            </button>
          )}
        </form>
      )}
      {wrong && (
        <p className="text-xs text-comp-signal" role="alert">
          {wrong}
        </p>
      )}
    </li>
  );
}

/** The student's own finished runs of this lab: score, and each question's result. */
function MyResults({ lab, refreshKey }: { lab: PracticeLabDetail; refreshKey: string }) {
  const [runs, setRuns] = useState<PracticeRun[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    // A run that was just stopped takes a moment to finish: look again shortly.
    const read = () =>
      api.getMyPracticeRuns(lab.id).then((r) => live && setRuns(r)).catch(() => live && setRuns([]));
    void read();
    const again = window.setTimeout(() => void read(), 8000);
    return () => {
      live = false;
      window.clearTimeout(again);
    };
  }, [lab.id, refreshKey]);

  if (!runs || runs.length === 0) return null;
  const shown = open ?? runs[0].id;
  return (
    <Panel>
      <PanelBody className="space-y-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <Trophy className="h-4 w-4 text-comp-text-faint" aria-hidden /> Your results
        </h2>
        <ul className="space-y-2">
          {runs.map((run) => {
            const right = Object.values(run.answers).filter((a) => a.correct).length;
            const questions = lab.lab_tasks.reduce((n, t) => n + t.questions.length, 0);
            const isOpen = run.id === shown;
            return (
              <li key={run.id} className="rounded-sm border border-comp-line">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  onClick={() => setOpen(isOpen ? "" : run.id)}
                  className="flex w-full flex-wrap items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-comp-panel-alt"
                >
                  <span>
                    {isOpen ? "▾" : "▸"} {new Date(run.ready_at ?? run.created_at).toLocaleString([], {
                      month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
                    })}{" "}
                    <span className="text-comp-text-dim">· {run.level_name} · {run.environment}</span>
                  </span>
                  <span className="font-comp-mono">
                    {run.score} / {run.total_points} pts · {right} of {questions} right
                    {Object.keys(run.hints).length > 0 && ` · ${Object.keys(run.hints).length} hint${Object.keys(run.hints).length === 1 ? "" : "s"}`}
                  </span>
                </button>
                {isOpen && (
                  <ol className="space-y-1 border-t border-comp-line px-3 py-2 text-sm">
                    {lab.lab_tasks.flatMap((task) =>
                      task.questions.map((q) => {
                        const a = run.answers[q.id];
                        return (
                          <li key={q.id} className="flex items-start justify-between gap-3">
                            <span className="flex items-start gap-1.5">
                              {a?.correct ? (
                                <Check className="mt-0.5 h-4 w-4 shrink-0 text-comp-telemetry" aria-label="right" />
                              ) : (
                                <span className="mt-0.5 inline-block h-4 w-4 shrink-0 text-center text-comp-text-faint" aria-label="not answered">–</span>
                              )}
                              {q.ask}
                            </span>
                            <span className="whitespace-nowrap font-comp-mono text-xs text-comp-text-faint">
                              {a?.correct ? `${a.points} of ${q.points}` : `0 of ${q.points}`}
                              {a && a.tries > 0 ? ` · ${a.tries} tr${a.tries === 1 ? "y" : "ies"}` : ""}
                            </span>
                          </li>
                        );
                      }),
                    )}
                  </ol>
                )}
                {isOpen && (
                  <div className="border-t border-comp-line px-3 py-2">
                    <SolveProfileCard runId={run.id} fileName={`${lab.key}-${(run.ready_at ?? run.created_at).slice(0, 16).replace(/[-:T]/g, "")}.pcap`} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        <p className="text-xs text-comp-text-faint">Press Play to go again. Each run starts at zero with new flags.</p>
      </PanelBody>
    </Panel>
  );
}
