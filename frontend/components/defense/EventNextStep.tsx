// The event page's "what now" for the white cell. Before the start: what is
// done and what is left. After that: where to run the event or read the scores.

import Link from "next/link";

import type { Defense, TeamSide } from "@/lib/api/defense";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { Button } from "@/components/ui/button";

type Step = { done: boolean; optional?: boolean; text: string; hash?: string; link?: string };

function setupSteps(defense: Defense, sides: TeamSide[], flags: number): Step[] {
  const blue = sides.filter((s) => s.side === "blue").length;
  const red = sides.length - blue;
  return [
    { done: blue > 0, text: blue > 0 ? `Blue teams: ${blue}` : "Enroll a team below and leave it on the blue side" },
    {
      done: red > 0,
      optional: true,
      text: red > 0 ? `Red teams: ${red}` : "Put a team on the red side, if one attacks",
    },
    {
      done: defense.path_id !== null,
      text: defense.path_id !== null ? "Services to score are chosen" : "Choose the path whose services are scored",
      hash: "setup",
      link: defense.path_id !== null ? "Change" : "Choose",
    },
    {
      done: flags > 0,
      optional: true,
      text: flags > 0 ? `Flags and questions: ${flags}` : "Add flags and questions",
      hash: "flags",
      link: flags > 0 ? "Change" : "Add",
    },
  ];
}

export function EventNextStep({ defense, sides, flags }: { defense: Defense; sides: TeamSide[]; flags: number }) {
  const page = `/events/${defense.event_id}/defense`;
  const link = "underline underline-offset-2 text-comp-text-dim hover:text-comp-text";

  if (defense.state !== "setup") {
    const over = defense.state === "ended";
    return (
      <Panel>
        <PanelBody className="flex flex-wrap items-center justify-between gap-3">
          <p className="font-comp-body text-sm text-comp-text">
            {over
              ? "The event is over. Score any late reports, then update the final scores."
              : defense.state === "paused"
                ? "The event is paused."
                : "The event is running."}
          </p>
          <Button size="sm" asChild>
            <Link href={`${page}#run`}>{over ? "Open the final scores" : "Open the controls"}</Link>
          </Button>
        </PanelBody>
      </Panel>
    );
  }

  const steps = setupSteps(defense, sides, flags);
  const ready = steps.every((s) => s.done || s.optional);
  return (
    <div className="space-y-3">
      <SectionHead label="Before you start" />
      <Panel>
        <PanelBody className="space-y-4">
          <ol className="space-y-2 font-comp-body text-sm">
            {steps.map((s) => (
              <li key={s.text} className="flex items-baseline gap-2">
                <span aria-hidden="true" className="w-4 text-comp-text-dim">
                  {s.done ? "✓" : "○"}
                </span>
                <span className={s.done ? "text-comp-text-dim" : "text-comp-text"}>
                  <span className="sr-only">{s.done ? "Done: " : "To do: "}</span>
                  {s.text}
                  {s.optional && !s.done && <span className="text-comp-text-faint"> (optional)</span>}
                </span>
                {s.hash && (
                  <Link href={`${page}#${s.hash}`} className={link}>
                    {s.link}
                  </Link>
                )}
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" asChild variant={ready ? "default" : "outline"}>
              <Link href={`${page}#${ready ? "run" : "setup"}`}>
                {ready ? "Next: test it and start" : "Open Defense scoring"}
              </Link>
            </Button>
            <span className="font-comp-body text-xs text-comp-text-dim">
              {ready
                ? "The next page has a dry run and the Start button. Nothing starts from here."
                : "You can start once every step that isn't optional is done."}
            </span>
          </div>
        </PanelBody>
      </Panel>
    </div>
  );
}
