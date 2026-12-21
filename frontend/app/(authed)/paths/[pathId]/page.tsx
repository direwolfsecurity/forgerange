"use client";

// One path. Left: the steps in order, with what to learn, labs to try and
// whether the step is signed off. Right: the open document (the path's
// intro, a step's guide, or another guide). Teachers also get the sign-off
// grid: one row per team, one box per step, with each team's company
// network, the step it is working on and how many of that step's build
// tasks it has ticked. Guides come back with the team's own addresses.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  BookOpen,
  Check,
  FlaskConical,
  FileText,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";

import { api } from "@/lib/api";
import type {
  PathDetail,
  PathDoc,
  PathRef,
  PathStep,
  PathTask,
  PathTeamRow,
  PathTeams,
} from "@/lib/api/paths";
import { Markdown, taskAnchor } from "@/components/paths/Markdown";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const INTRO = "intro";
// Whether the step list is folded away, so the guide gets the whole width.
// Remembered in this browser only.
const LIST_KEY = "forgerange.paths.stepListHidden";

// The page scrolls inside the app's main column (AppShell), not the window.
function scrollArea(): HTMLElement | null {
  return typeof document === "undefined" ? null : document.getElementById("fr-main");
}

function scrollToTop() {
  scrollArea()?.scrollTo({ top: 0, behavior: "smooth" });
}

function RefLink({ item, kind }: { item: PathRef; kind: "learn" | "lab" }) {
  const Icon = kind === "learn" ? BookOpen : FlaskConical;
  const mark = item.done ? (
    <Check className="h-3.5 w-3.5 text-comp-telemetry" aria-label="done" />
  ) : null;
  if (!item.id) {
    return (
      <li
        className="flex items-center gap-2 text-comp-text-faint"
        title="Not loaded on this server yet"
      >
        <Icon className="h-3.5 w-3.5" />
        {item.title} <span className="text-xs">(not on this server)</span>
      </li>
    );
  }
  const href = kind === "learn" ? `/learn/${item.id}` : `/practice/${item.id}`;
  return (
    <li className="flex items-center gap-2">
      <Icon className="h-3.5 w-3.5 text-comp-text-dim" />
      <Link href={href} className="underline-offset-2 hover:underline">
        {item.title}
      </Link>
      {mark}
    </li>
  );
}

function TaskList({
  tasks,
  canTick,
  onTick,
  onGo,
}: {
  tasks: PathTask[];
  canTick: boolean;
  onTick: (task: PathTask, done: boolean) => Promise<void>;
  onGo: (task: PathTask) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const done = tasks.filter((t) => t.done).length;
  return (
    <div>
      <p className="text-xs uppercase tracking-wide text-comp-text-faint">
        Build tasks {done} of {tasks.length} done
      </p>
      <ul className="mt-1 flex flex-col gap-1">
        {tasks.map((t) => (
          <li key={t.id}>
            <div className="flex items-start gap-2">
              <input
                type="checkbox"
                className="mt-1"
                aria-label={`${t.id} done`}
                checked={t.done}
                disabled={!canTick || busy === t.id}
                onChange={async (e) => {
                  setBusy(t.id);
                  try {
                    await onTick(t, e.target.checked);
                  } finally {
                    setBusy(null);
                  }
                }}
              />
              {/* The task's name jumps to its part of the guide. */}
              <button
                type="button"
                onClick={() => onGo(t)}
                className="text-left underline-offset-2 hover:text-comp-telemetry hover:underline"
                title="Go to this task in the guide"
              >
                <span className="font-comp-mono text-xs text-comp-text-dim">
                  {t.id}
                </span>{" "}
                {t.title}
              </button>
            </div>
          </li>
        ))}
      </ul>
      {canTick && (
        <p className="mt-1 text-xs text-comp-text-faint">
          Tick a task when your team has done it. Your teacher signs the tier
          off.
        </p>
      )}
    </div>
  );
}

function StepRow({
  step,
  number,
  isNext,
  isCurrent,
  open,
  onOpen,
  canTick,
  onTick,
  onGo,
}: {
  step: PathStep;
  number: number;
  isNext: boolean;
  isCurrent: boolean;
  open: boolean;
  onOpen: () => void;
  canTick: boolean;
  onTick: (task: PathTask, done: boolean) => Promise<void>;
  onGo: (task: PathTask) => void;
}) {
  return (
    <Panel alt={open} className={cn(isNext && "border-comp-signal")}>
      <PanelBody className="flex flex-col gap-2 p-3">
        <button
          type="button"
          onClick={onOpen}
          className="flex items-start gap-3 text-left"
        >
          <span
            className={cn(
              "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-sm border font-comp-mono text-xs",
              step.passed
                ? "border-comp-telemetry text-comp-telemetry"
                : "border-comp-line text-comp-text-dim",
            )}
          >
            {step.passed ? (
              <Check className="h-4 w-4" aria-label="passed" />
            ) : (
              number
            )}
          </span>
          <span className="flex-1">
            <span className="block font-medium">{step.title}</span>
            <span className="block text-xs text-comp-text-dim">
              {step.phase}
              {isNext && (
                <span className="ml-2 text-comp-signal">
                  {isCurrent ? "Working on this" : "Up next"}
                </span>
              )}
              {!step.passed &&
                step.tasks.length > 0 &&
                step.tasks.some((t) => t.done) && (
                  <span className="ml-2">
                    {step.tasks.filter((t) => t.done).length}/
                    {step.tasks.length} tasks
                  </span>
                )}
              {step.passed && step.passed_at && (
                <span className="ml-2">
                  Signed off {new Date(step.passed_at).toLocaleDateString()}
                </span>
              )}
            </span>
          </span>
        </button>
        {open && (
          <div className="flex flex-col gap-2 pl-9 text-sm">
            {step.note && (
              <p className="text-comp-text-dim">
                Teacher&apos;s note: {step.note}
              </p>
            )}
            {step.tasks.length > 0 && (
              <TaskList
                tasks={step.tasks}
                canTick={canTick}
                onTick={onTick}
                onGo={onGo}
              />
            )}
            {step.learn.length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-wide text-comp-text-faint">
                  Learn first
                </p>
                <ul className="mt-1 flex flex-col gap-1">
                  {step.learn.map((r) => (
                    <RefLink key={r.key} item={r} kind="learn" />
                  ))}
                </ul>
              </div>
            )}
            {step.labs.length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-wide text-comp-text-faint">
                  Try it
                </p>
                <ul className="mt-1 flex flex-col gap-1">
                  {step.labs.map((r) => (
                    <RefLink key={r.key} item={r} kind="lab" />
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}

function SeatCell({
  row,
  onSet,
}: {
  row: PathTeamRow;
  onSet: (seat: number | null) => void;
}) {
  const value = row.seat ?? row.suggested_seat;
  const options = Array.from(
    new Set([...row.seat_options, ...(value ? [value] : [])]),
  ).sort((a, b) => a - b);
  return (
    <select
      aria-label={`${row.name}: company network`}
      className="rounded-sm border border-comp-line bg-comp-panel text-comp-text px-1 py-0.5 font-comp-mono text-xs"
      value={value ?? ""}
      onChange={(e) => {
        const raw = e.target.value;
        if (raw === "other") {
          const typed = window.prompt(
            "Company network number (105 means 192.168.105.0/24)",
          );
          const n = typed ? Number(typed) : NaN;
          if (Number.isInteger(n) && n >= 1 && n <= 254) onSet(n);
          return;
        }
        onSet(raw ? Number(raw) : null);
      }}
    >
      <option value="">not set</option>
      {options.map((n) => (
        <option key={n} value={n}>
          {n}
          {row.seat === null && n === row.suggested_seat
            ? " (from equipment)"
            : ""}
        </option>
      ))}
      <option value="other">other…</option>
    </select>
  );
}

function SignoffGrid({
  path,
  onViewAs,
}: {
  path: PathDetail;
  onViewAs: (teamId: string, name: string) => void;
}) {
  const [grid, setGrid] = useState<PathTeams | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [everyStep, setEveryStep] = useState<string>(
    path.step_list[0]?.id ?? "",
  );

  const replaceRow = (row: PathTeamRow) =>
    setGrid((g) =>
      g
        ? {
            ...g,
            teams: g.teams.map((t) => (t.team_id === row.team_id ? row : t)),
          }
        : g,
    );

  const setState = async (
    teamId: string,
    body: { seat?: number | null; current_step?: string | null },
  ) => {
    setError(null);
    try {
      replaceRow(
        await api.setPathTeamState(path.id, { team_id: teamId, ...body }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  };

  const setEvery = async () => {
    if (!everyStep) return;
    const title =
      path.step_list.find((s) => s.id === everyStep)?.title ?? everyStep;
    if (!window.confirm(`Put every team on ${title}?`)) return;
    setError(null);
    try {
      setGrid(await api.setEveryPathTeam(path.id, everyStep));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  };

  useEffect(() => {
    api
      .getPathTeams(path.id)
      .then(setGrid)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load teams"),
      );
  }, [path.id]);

  const toggle = async (teamId: string, stepId: string, passed: boolean) => {
    const cell = `${teamId}:${stepId}`;
    setBusy(cell);
    setError(null);
    try {
      replaceRow(
        await api.setPathSignoff(path.id, {
          team_id: teamId,
          step_id: stepId,
          passed,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel>
      <PanelBody className="flex flex-col gap-3 p-4">
        <SectionHead label="Teams (teachers)" count={grid?.teams.length} />
        <p className="text-sm">
          <Link href={`/paths/${path.id}/progress`} className="underline">
            Tier progress: timeline, dates and services for grading
          </Link>
        </p>
        <p className="text-sm text-comp-text-dim">
          Set each team&apos;s company network (its guides then show its own
          addresses) and the step it is working on. Tick a step&apos;s box when
          the team shows you it working: the team moves on to the next step.
          Untick it if something breaks and they have to fix it again.
        </p>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span>Put every team on</span>
          <select
            aria-label="Step for every team"
            className="rounded-sm border border-comp-line bg-comp-panel text-comp-text px-1 py-0.5"
            value={everyStep}
            onChange={(e) => setEveryStep(e.target.value)}
          >
            {path.step_list.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <Button variant="outline" size="sm" onClick={() => void setEvery()}>
            Set
          </Button>
        </div>
        {error && <p className="text-sm text-comp-signal">{error}</p>}
        {grid && grid.teams.length === 0 && (
          <p className="text-sm text-comp-text-dim">No teams yet.</p>
        )}
        {grid && grid.teams.length > 0 && (
          <div className="overflow-x-auto">
            <table className="border-collapse text-sm">
              <thead>
                <tr>
                  <th className="px-2 py-1 text-left">Team</th>
                  <th className="px-2 py-1 text-left">Network</th>
                  <th className="px-2 py-1 text-left">Working on</th>
                  <th className="px-2 py-1 text-left">Tasks</th>
                  {grid.steps.map((s, i) => (
                    <th
                      key={s.id}
                      className="px-1 py-1 font-comp-mono text-xs"
                      title={s.title}
                    >
                      {i}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {grid.teams.map((t) => {
                  const done = new Set(t.passed.map((p) => p.step_id));
                  return (
                    <tr key={t.team_id} className="border-t border-comp-line">
                      <td className="whitespace-nowrap px-2 py-1">
                        <button
                          type="button"
                          className="underline-offset-2 hover:underline"
                          title="Read the guides as this team sees them"
                          onClick={() => onViewAs(t.team_id, t.name)}
                        >
                          {t.name}
                        </button>
                      </td>
                      <td className="px-2 py-1">
                        <SeatCell
                          row={t}
                          onSet={(seat) => void setState(t.team_id, { seat })}
                        />
                      </td>
                      <td className="px-2 py-1">
                        <select
                          aria-label={`${t.name}: working on`}
                          className="max-w-[12rem] rounded-sm border border-comp-line bg-comp-panel text-comp-text px-1 py-0.5 text-xs"
                          value={t.current_step ?? ""}
                          onChange={(e) =>
                            void setState(t.team_id, {
                              current_step: e.target.value || null,
                            })
                          }
                        >
                          <option value="">not set</option>
                          {grid.steps.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.title}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="whitespace-nowrap px-2 py-1 font-comp-mono text-xs text-comp-text-dim">
                        {t.current_step && t.tasks_total > 0
                          ? `${t.tasks_done}/${t.tasks_total}`
                          : "–"}
                      </td>
                      {grid.steps.map((s) => (
                        <td key={s.id} className="px-1 py-1 text-center">
                          <input
                            type="checkbox"
                            aria-label={`${t.name}: ${s.title}`}
                            checked={done.has(s.id)}
                            disabled={busy === `${t.team_id}:${s.id}`}
                            onChange={(e) =>
                              void toggle(t.team_id, s.id, e.target.checked)
                            }
                          />
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </PanelBody>
    </Panel>
  );
}

export default function PathPage() {
  const pathId = useParams().pathId as string;
  const [path, setPath] = useState<PathDetail | null>(null);
  const [openStep, setOpenStep] = useState<string | null>(null);
  const [docId, setDocId] = useState<string>(INTRO);
  // The loaded document, with the id it was asked for (null while loading).
  const [doc, setDoc] = useState<{ asked: string; doc: PathDoc } | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Teachers: read the guides as one team sees them (its own addresses).
  const [viewAs, setViewAs] = useState<{ id: string; name: string } | null>(
    null,
  );

  useEffect(() => {
    api
      .getPath(pathId)
      .then((p) => {
        setPath(p);
        setOpenStep(p.next_step);
        // Once a team has started, open the step they are on; before that, the intro.
        if (p.passed > 0 && p.next_step) setDocId(p.next_step);
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Could not load the path",
        ),
      );
  }, [pathId]);

  const [listHidden, setListHidden] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined") return;
    setListHidden(window.localStorage.getItem(LIST_KEY) === "1");
  }, []);
  const toggleList = () => {
    const next = !listHidden;
    setListHidden(next);
    if (typeof window !== "undefined")
      window.localStorage.setItem(LIST_KEY, next ? "1" : "0");
  };

  const viewAsId = viewAs?.id;
  useEffect(() => {
    api
      .getPathDoc(pathId, docId, viewAsId)
      .then((d) => setDoc({ asked: docId, doc: d }))
      .catch(() =>
        setDoc({
          asked: docId,
          doc: {
            id: docId,
            title: "",
            markdown: "This document could not be loaded.",
          },
        }),
      );
  }, [pathId, docId, viewAsId]);

  const tick = async (stepId: string, task: PathTask, done: boolean) => {
    if (!path?.team_id) return;
    const saved = await api.tickPathTask(path.id, {
      team_id: path.team_id,
      step_id: stepId,
      task_id: task.id,
      done,
    });
    setPath((p) =>
      p
        ? {
            ...p,
            step_list: p.step_list.map((s) =>
              s.id === stepId
                ? {
                    ...s,
                    tasks: s.tasks.map((t) => (t.id === saved.id ? saved : t)),
                  }
                : s,
            ),
          }
        : p,
    );
  };

  // A task name was clicked: open its step's guide and scroll to the task.
  const [goTask, setGoTask] = useState<{ step: string; task: string } | null>(
    null,
  );
  const showDoc = useCallback((id: string) => {
    setDocId(id);
    setGoTask(null);
    scrollToTop();
  }, []);

  const goToTask = (stepId: string, task: PathTask) => {
    setDocId(stepId);
    setGoTask({ step: stepId, task: task.id });
  };
  useEffect(() => {
    if (!goTask || !doc || doc.asked !== goTask.step) return;
    const el = document.getElementById(taskAnchor(goTask.task));
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "start" });
    el.classList.add("ring-2", "ring-comp-telemetry");
    const timer = window.setTimeout(
      () => el.classList.remove("ring-2", "ring-comp-telemetry"),
      2000,
    );
    return () => window.clearTimeout(timer);
  }, [goTask, doc]);

  const toggleActive = async () => {
    if (!path) return;
    const s = await api.setPathActive(path.id, !path.active);
    setPath({ ...path, active: s.active });
  };

  if (error) return <p className="p-6 text-comp-signal">{error}</p>;
  if (!path) return <p className="p-6 text-sm text-comp-text-dim">Loading…</p>;

  return (
    <div className="flex flex-col gap-6 p-6">
      <div className="flex flex-wrap items-center gap-3">
        <Link
          href="/paths"
          className="text-comp-text-dim hover:text-comp-text"
          aria-label="All paths"
        >
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <h1 className="text-2xl font-semibold">{path.title}</h1>
        <span className="text-sm text-comp-text-dim">
          {path.teacher && path.unit === "team" && !path.team_name
            ? "Teacher view: sign-offs are at the bottom"
            : `${path.passed} of ${path.steps} passed`}
          {path.unit === "team" &&
            !path.teacher &&
            !path.team_name &&
            " (you are not on a team yet)"}
          {path.unit === "team" && path.team_name && ` by ${path.team_name}`}
          {path.unit === "team" && path.team_name && path.seat !== null && (
            <span className="ml-2 font-comp-mono">
              network 192.168.{path.seat}.0/24
            </span>
          )}
        </span>
        {path.teacher && (
          <Button
            variant="outline"
            size="sm"
            className="ml-auto"
            onClick={() => void toggleActive()}
          >
            {path.active ? "Hide from students" : "Show to students"}
          </Button>
        )}
      </div>

      {/* minmax(0, 1fr): a wide code block or table scrolls inside the guide
          instead of pushing the guide off the right edge of the screen. */}
      <div
        className={cn(
          "grid gap-6",
          listHidden
            ? "grid-cols-[minmax(0,1fr)]"
            : "lg:grid-cols-[17rem_minmax(0,1fr)] xl:grid-cols-[19rem_minmax(0,1fr)]",
        )}
      >
        {/* The steps stay on screen while the guide scrolls (wide screens). */}
        <div
          className={cn(
            "flex min-w-0 flex-col gap-2",
            "lg:sticky lg:top-0 lg:max-h-[calc(100dvh-9rem)] lg:self-start lg:overflow-y-auto lg:overscroll-contain lg:pr-1",
            listHidden && "hidden",
          )}
        >
          <button
            type="button"
            onClick={toggleList}
            className="flex items-center gap-2 self-start text-left text-xs text-comp-text-dim hover:text-comp-text"
            title="Hide the steps so the guide gets the whole width"
          >
            <PanelLeftClose className="h-4 w-4" /> Hide steps
          </button>
          <button
            type="button"
            onClick={() => showDoc(INTRO)}
            className={cn(
              "flex items-center gap-2 text-left text-sm",
              docId === INTRO && "text-comp-telemetry",
            )}
          >
            <FileText className="h-4 w-4" /> About this path
          </button>
          <SectionHead
            label="Steps"
            count={path.step_list.length}
            className="mt-2"
          />
          {path.next_step && !(path.teacher && !path.team_name) && (
            <p className="text-xs text-comp-text-faint">
              <span className="text-comp-signal">Amber edge</span>: the tier
              your team is on now. Click a task to jump to it in the guide.
            </p>
          )}
          {path.step_list.map((s, i) => (
            <StepRow
              key={s.id}
              step={s}
              number={i}
              isNext={
                s.id === path.next_step && !(path.teacher && !path.team_name)
              }
              isCurrent={s.id === path.current_step}
              canTick={path.unit === "team" && !!path.team_id}
              onTick={(task, done) => tick(s.id, task, done)}
              onGo={(task) => goToTask(s.id, task)}
              open={openStep === s.id}
              onOpen={() => {
                setOpenStep(openStep === s.id ? null : s.id);
                showDoc(s.id);
              }}
            />
          ))}
          {path.guides.length > 0 && (
            <>
              <SectionHead
                label="Guides"
                count={path.guides.length}
                className="mt-4"
              />
              {path.guides.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => showDoc(g.id)}
                  className={cn(
                    "flex items-center gap-2 text-left text-sm",
                    docId === g.id && "text-comp-telemetry",
                  )}
                >
                  <FileText className="h-4 w-4" /> {g.title}
                  {g.audience === "teachers" && (
                    <span className="text-xs text-comp-text-faint">
                      teachers
                    </span>
                  )}
                </button>
              ))}
            </>
          )}
        </div>

        <Panel className="min-w-0">
          <PanelBody className="p-4 sm:p-6">
            {listHidden && (
              <Button
                variant="outline"
                size="sm"
                className="sticky top-0 z-10 mb-4 bg-comp-panel"
                onClick={toggleList}
                title="Show the steps and their build tasks again"
              >
                <PanelLeftOpen className="mr-1 h-4 w-4" /> Show steps
              </Button>
            )}
            {viewAs && (
              <p className="mb-4 flex flex-wrap items-center gap-2 text-sm text-comp-text-dim">
                Reading as {viewAs.name}
                {doc?.doc.seat != null && (
                  <span className="font-comp-mono">
                    (192.168.{doc.doc.seat}.0/24)
                  </span>
                )}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setViewAs(null)}
                >
                  Back to the plain guide
                </Button>
              </p>
            )}
            {doc === null || doc.asked !== docId ? (
              <p className="text-sm text-comp-text-dim">Loading…</p>
            ) : (
              <Markdown
                text={doc.doc.markdown}
                docFiles={path.doc_files}
                onDoc={showDoc}
              />
            )}
          </PanelBody>
        </Panel>
      </div>

      {path.teacher && path.unit === "team" && (
        <SignoffGrid
          path={path}
          onViewAs={(id, name) => {
            setViewAs({ id, name });
            scrollToTop();
          }}
        />
      )}
    </div>
  );
}
