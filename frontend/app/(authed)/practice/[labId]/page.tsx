"use client";

// One Practice lab: what it is, the machines you get, and its instructions at the level you pick.
//
// The level is the Dreyfus instruction model: the same tasks and questions at every level, with less
// help as you go up. Novice shows the exact command and what you should see; Advanced beginner names
// the tool; Competent and Proficient give the goal; Expert gives only the lab's objective. Some levels
// offer a hint, which costs half that task's points.
//
// Play starts the lab on a practice server (one lab at a time); the Kali screen opens in its own tab.
// Answering and scoring come in the next step.

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, usePathname, useRouter, useSearchParams } from "next/navigation";
import { ArrowLeft, Flag, Lightbulb, Monitor, Play, Server } from "lucide-react";

import { api } from "@/lib/api";
import { LEVEL_LABEL } from "@/lib/api/learn";
import { RUN_ACTIVE, type LabTask, type PracticeLabDetail } from "@/lib/api/practice";
import { Panel, PanelBody } from "@/components/competition";
import { PackCredits } from "@/components/learn/PackCredits";
import { RunBar } from "@/components/practice/RunBar";
import { useRun } from "@/components/practice/useRun";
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
  return Number.isInteger(n) && n >= 1 && n <= 5 ? n : 1;
}

function PracticeLab() {
  const labId = useParams().labId as string;
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const level = pickLevel(params.get("level"));

  const [lab, setLab] = useState<PracticeLabDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { run, setRun, loaded, secondsLeft } = useRun();
  const [starting, setStarting] = useState(false);
  const [playError, setPlayError] = useState<string | null>(null);

  const going = run && RUN_ACTIVE.includes(run.state) ? run : null;
  const here = run && run.lab_id === labId ? run : null;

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
      {going && going.lab_id !== labId && (
        <p className="text-sm text-comp-text-dim">
          You have another lab going: <Link className="underline" href={`/practice/${going.lab_id}`}>{going.title}</Link>.
          Stop it there to play this one.
        </p>
      )}

      {/* Level picker */}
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
              <span className="font-comp-mono text-xs text-comp-text-faint">{l.level}</span> {l.name}
              {l.hints && <Lightbulb className="ml-1 inline h-3.5 w-3.5 text-comp-text-faint" aria-label="hints" />}
            </button>
          ))}
        </div>
        <p className="text-xs text-comp-text-faint">{LEVEL_HELP[level]}</p>
      </section>

      {/* Objective and machines */}
      <Panel>
        <PanelBody className="space-y-4">
          {lab.objective && (
            <div>
              <h2 className="text-sm font-semibold">Objective</h2>
              <p className="mt-1 whitespace-pre-wrap">{lab.objective}</p>
            </div>
          )}
          {lab.intro && <p className="whitespace-pre-wrap text-sm text-comp-text-dim">{lab.intro}</p>}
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
                  <span className="font-comp-mono">{m.ip}</span>
                  <span className="text-comp-text-dim">
                    {m.role === "attacker" ? `${m.id} (yours: you work from here)` : m.id === "target" ? "target" : `${m.id} (target)`}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </PanelBody>
      </Panel>

      {/* Tasks */}
      <ol className="space-y-4">
        {lab.lab_tasks.map((task, i) => (
          <TaskCard key={task.id} task={task} index={i + 1} />
        ))}
      </ol>
    </div>
  );
}

const LEVEL_HELP: Record<number, string> = {
  1: "Novice: every step tells you the tool, the exact command and what you should see.",
  2: "Advanced beginner: each step names the tool to use. You work out the command.",
  3: "Competent: each step gives the goal. You pick the tool.",
  4: "Proficient: the goal of each step, nothing more.",
  5: "Expert: just the lab's objective and the questions. No hints.",
};

function TaskCard({ task, index }: { task: LabTask; index: number }) {
  const t = task.text;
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
          {task.hint_available && (
            <button
              type="button"
              disabled
              className="inline-flex items-center gap-1 text-xs text-comp-text-faint"
              title="Hints open when your lab is running"
            >
              <Lightbulb className="h-3.5 w-3.5" aria-hidden /> Hint (costs half of this task&apos;s points)
            </button>
          )}
          <ul className="space-y-2 border-t border-comp-line pt-3">
            {task.questions.map((q) => (
              <li key={q.id} className="space-y-1">
                <div className="flex items-start justify-between gap-3 text-sm">
                  <span>{q.ask}</span>
                  <span className="whitespace-nowrap font-comp-mono text-xs text-comp-text-faint">{q.points} pts</span>
                </div>
                <div className="flex items-center gap-2">
                  {q.kind === "flag" && <Flag className="h-4 w-4 text-comp-text-faint" aria-hidden />}
                  <input
                    disabled
                    placeholder={q.kind === "flag" ? "DW{…}" : "Your answer"}
                    aria-label={q.ask}
                    className="w-full max-w-sm rounded-sm border border-comp-line bg-comp-panel px-2 py-1 text-sm opacity-60"
                  />
                </div>
              </li>
            ))}
          </ul>
        </PanelBody>
      </Panel>
    </li>
  );
}
