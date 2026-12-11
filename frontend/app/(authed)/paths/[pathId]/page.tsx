"use client";

// One path. Left: the steps in order, with what to learn, labs to try and
// whether the step is signed off. Right: the open document (the path's
// intro, a step's guide, or another guide). Teachers also get the sign-off
// grid: one row per team, one box per step.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, BookOpen, Check, FlaskConical, FileText } from "lucide-react";

import { api } from "@/lib/api";
import type { PathDetail, PathDoc, PathRef, PathStep, PathTeams } from "@/lib/api/paths";
import { Markdown } from "@/components/paths/Markdown";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const INTRO = "intro";

function RefLink({ item, kind }: { item: PathRef; kind: "learn" | "lab" }) {
  const Icon = kind === "learn" ? BookOpen : FlaskConical;
  const mark = item.done ? <Check className="h-3.5 w-3.5 text-comp-telemetry" aria-label="done" /> : null;
  if (!item.id) {
    return (
      <li className="flex items-center gap-2 text-comp-text-faint" title="Not loaded on this server yet">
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

function StepRow({
  step,
  number,
  isNext,
  open,
  onOpen,
}: {
  step: PathStep;
  number: number;
  isNext: boolean;
  open: boolean;
  onOpen: () => void;
}) {
  return (
    <Panel alt={open} className={cn(isNext && "border-comp-signal")}>
      <PanelBody className="flex flex-col gap-2 p-3">
        <button type="button" onClick={onOpen} className="flex items-start gap-3 text-left">
          <span
            className={cn(
              "mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-sm border font-comp-mono text-xs",
              step.passed ? "border-comp-telemetry text-comp-telemetry" : "border-comp-line text-comp-text-dim",
            )}
          >
            {step.passed ? <Check className="h-4 w-4" aria-label="passed" /> : number}
          </span>
          <span className="flex-1">
            <span className="block font-medium">{step.title}</span>
            <span className="block text-xs text-comp-text-dim">
              {step.phase}
              {isNext && <span className="ml-2 text-comp-signal">Up next</span>}
              {step.passed && step.passed_at && (
                <span className="ml-2">Signed off {new Date(step.passed_at).toLocaleDateString()}</span>
              )}
            </span>
          </span>
        </button>
        {open && (
          <div className="flex flex-col gap-2 pl-9 text-sm">
            {step.note && <p className="text-comp-text-dim">Teacher&apos;s note: {step.note}</p>}
            {step.learn.length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-wide text-comp-text-faint">Learn first</p>
                <ul className="mt-1 flex flex-col gap-1">
                  {step.learn.map((r) => (
                    <RefLink key={r.key} item={r} kind="learn" />
                  ))}
                </ul>
              </div>
            )}
            {step.labs.length > 0 && (
              <div>
                <p className="text-xs uppercase tracking-wide text-comp-text-faint">Try it</p>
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

function SignoffGrid({ path }: { path: PathDetail }) {
  const [grid, setGrid] = useState<PathTeams | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPathTeams(path.id)
      .then(setGrid)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load teams"));
  }, [path.id]);

  const toggle = async (teamId: string, stepId: string, passed: boolean) => {
    const cell = `${teamId}:${stepId}`;
    setBusy(cell);
    setError(null);
    try {
      const row = await api.setPathSignoff(path.id, { team_id: teamId, step_id: stepId, passed });
      setGrid((g) => (g ? { ...g, teams: g.teams.map((t) => (t.team_id === teamId ? row : t)) } : g));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel>
      <PanelBody className="flex flex-col gap-3 p-4">
        <SectionHead label="Sign-offs (teachers)" count={grid?.teams.length} />
        <p className="text-sm text-comp-text-dim">
          Tick a box when the team shows you the step working. Untick it if something breaks and they have to fix it
          again.
        </p>
        {error && <p className="text-sm text-comp-signal">{error}</p>}
        {grid && grid.teams.length === 0 && <p className="text-sm text-comp-text-dim">No teams yet.</p>}
        {grid && grid.teams.length > 0 && (
          <div className="overflow-x-auto">
            <table className="border-collapse text-sm">
              <thead>
                <tr>
                  <th className="px-2 py-1 text-left">Team</th>
                  {grid.steps.map((s, i) => (
                    <th key={s.id} className="px-1 py-1 font-comp-mono text-xs" title={s.title}>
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
                      <td className="whitespace-nowrap px-2 py-1">{t.name}</td>
                      {grid.steps.map((s) => (
                        <td key={s.id} className="px-1 py-1 text-center">
                          <input
                            type="checkbox"
                            aria-label={`${t.name}: ${s.title}`}
                            checked={done.has(s.id)}
                            disabled={busy === `${t.team_id}:${s.id}`}
                            onChange={(e) => void toggle(t.team_id, s.id, e.target.checked)}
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

  useEffect(() => {
    api
      .getPath(pathId)
      .then((p) => {
        setPath(p);
        setOpenStep(p.next_step);
        // Once a team has started, open the step they are on; before that, the intro.
        if (p.passed > 0 && p.next_step) setDocId(p.next_step);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the path"));
  }, [pathId]);

  useEffect(() => {
    api
      .getPathDoc(pathId, docId)
      .then((d) => setDoc({ asked: docId, doc: d }))
      .catch(() =>
        setDoc({ asked: docId, doc: { id: docId, title: "", markdown: "This document could not be loaded." } }),
      );
  }, [pathId, docId]);

  const showDoc = useCallback((id: string) => {
    setDocId(id);
    if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
  }, []);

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
        <Link href="/paths" className="text-comp-text-dim hover:text-comp-text" aria-label="All paths">
          <ArrowLeft className="h-5 w-5" />
        </Link>
        <h1 className="text-2xl font-semibold">{path.title}</h1>
        <span className="text-sm text-comp-text-dim">
          {path.teacher && path.unit === "team" && !path.team_name
            ? "Teacher view: sign-offs are at the bottom"
            : `${path.passed} of ${path.steps} passed`}
          {path.unit === "team" && !path.teacher && !path.team_name && " (you are not on a team yet)"}
          {path.unit === "team" && path.team_name && ` by ${path.team_name}`}
        </span>
        {path.teacher && (
          <Button variant="outline" size="sm" className="ml-auto" onClick={() => void toggleActive()}>
            {path.active ? "Hide from students" : "Show to students"}
          </Button>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={() => showDoc(INTRO)}
            className={cn("flex items-center gap-2 text-left text-sm", docId === INTRO && "text-comp-telemetry")}
          >
            <FileText className="h-4 w-4" /> About this path
          </button>
          <SectionHead label="Steps" count={path.step_list.length} className="mt-2" />
          {path.step_list.map((s, i) => (
            <StepRow
              key={s.id}
              step={s}
              number={i}
              isNext={s.id === path.next_step && !(path.teacher && !path.team_name)}
              open={openStep === s.id}
              onOpen={() => {
                setOpenStep(openStep === s.id ? null : s.id);
                showDoc(s.id);
              }}
            />
          ))}
          {path.guides.length > 0 && (
            <>
              <SectionHead label="Guides" count={path.guides.length} className="mt-4" />
              {path.guides.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => showDoc(g.id)}
                  className={cn("flex items-center gap-2 text-left text-sm", docId === g.id && "text-comp-telemetry")}
                >
                  <FileText className="h-4 w-4" /> {g.title}
                  {g.audience === "teachers" && <span className="text-xs text-comp-text-faint">teachers</span>}
                </button>
              ))}
            </>
          )}
        </div>

        <Panel>
          <PanelBody className="p-6">
            {doc === null || doc.asked !== docId ? (
              <p className="text-sm text-comp-text-dim">Loading…</p>
            ) : (
              <Markdown text={doc.doc.markdown} docFiles={path.doc_files} onDoc={showDoc} />
            )}
          </PanelBody>
        </Panel>
      </div>

      {path.teacher && path.unit === "team" && <SignoffGrid path={path} />}
    </div>
  );
}
