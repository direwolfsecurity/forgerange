// frontend/app/(authed)/page.tsx
//
// Home (menu plan, Tim 2026-12-18). A player sees a live event first, then
// their team and where their team is on each path. A teacher sees Getting
// started until its steps are done (or hidden), and lands on Class > Progress after that.

"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import type { GettingStarted as Steps } from "@/lib/api/gettingStarted";
import type { LiveEvent } from "@/lib/api/defense";
import type { PathDetail } from "@/lib/api/paths";
import type { MyTeam } from "@/lib/api/teamEquipment";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { GettingStarted, isFinished } from "@/components/progress/GettingStarted";

const PROGRESS = "/admin/learn-progress";
const HIDDEN = "fr-getting-started-hidden";      // in this browser only

function stepTitle(path: PathDetail, id: string | null): string | null {
  if (!id) return null;
  return path.step_list.find((s) => s.id === id)?.title ?? id;
}

export default function AuthedHome() {
  const router = useRouter();
  const { me, capabilities } = useAppShell();
  const teacher = capabilities.includes("*") || capabilities.includes("teams:read");

  const [teams, setTeams] = useState<MyTeam[] | null>(null);
  const [paths, setPaths] = useState<PathDetail[]>([]);
  const [live, setLive] = useState<LiveEvent[]>([]);

  const [steps, setSteps] = useState<Steps | null>(null);

  useEffect(() => {
    if (!teacher) return;
    if (localStorage.getItem(HIDDEN)) {
      router.replace(PROGRESS);
      return;
    }
    let cancelled = false;
    api
      .gettingStarted()
      .then((s) => {
        if (cancelled) return;
        if (isFinished(s)) router.replace(PROGRESS);
        else setSteps(s);
      })
      .catch(() => { if (!cancelled) router.replace(PROGRESS); });
    return () => { cancelled = true; };
  }, [teacher, router]);

  useEffect(() => {
    if (teacher) return;
    let cancelled = false;
    api.myTeams().then((t) => { if (!cancelled) setTeams(t ?? []); }).catch(() => setTeams([]));
    api.getMyLiveEvents().then((l) => { if (!cancelled) setLive(l ?? []); }).catch(() => undefined);
    api.listPaths()
      .then((list) => Promise.all((list ?? []).filter((p) => p.active).map((p) => api.getPath(p.id))))
      .then((details) => { if (!cancelled) setPaths(details); })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, [teacher]);

  if (teacher && steps) {
    return (
      <GettingStarted
        steps={steps}
        onHide={() => {
          localStorage.setItem(HIDDEN, "1");
          router.replace(PROGRESS);
        }}
      />
    );
  }
  if (teacher) return <p className="p-6 text-sm text-muted-foreground">Opening Progress…</p>;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-2 sm:p-4">
      <h1 className="text-2xl font-semibold">Welcome, {me.username}</h1>

      {live.length > 0 && (
        <section className="space-y-2">
          <SectionHead label="Live now" count={live.length} />
          {live.map((ev) => (
            <Link key={`${ev.event_id}-${ev.team_id}`} href={`/events/${ev.event_id}/team`} className="block">
              <Panel className="border-comp-signal/60">
                <PanelBody>
                  <div className="font-medium">{ev.event_name}</div>
                  <p className="text-sm text-muted-foreground">
                    {ev.state === "paused" ? "Paused" : "Running"} · {ev.team_name}
                    {ev.side ? ` · ${ev.side} team` : ""} · open your event page
                  </p>
                </PanelBody>
              </Panel>
            </Link>
          ))}
        </section>
      )}

      <section className="space-y-2">
        <SectionHead label="My team" count={teams?.length ?? 0} />
        {teams === null ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : teams.length === 0 ? (
          <p className="text-sm text-muted-foreground">You are not on a team yet. Your teacher puts you on one.</p>
        ) : (
          teams.map((team) => (
            <Link key={team.team_id} href="/team" className="block">
              <Panel>
                <PanelBody>
                  <div className="font-medium">{team.name}</div>
                  <p className="text-sm text-muted-foreground">
                    {team.members.join(", ")} · {team.equipment.length} piece{team.equipment.length === 1 ? "" : "s"} of equipment
                  </p>
                </PanelBody>
              </Panel>
            </Link>
          ))
        )}
      </section>

      <section className="space-y-2">
        <SectionHead label="Where you are" count={paths.length} />
        {paths.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No paths yet. Try <Link className="underline" href="/learn">Learn</Link> or{" "}
            <Link className="underline" href="/practice">Practice</Link>.
          </p>
        ) : (
          paths.map((path) => {
            const now = stepTitle(path, path.current_step ?? path.next_step);
            return (
              <Link key={path.id} href={`/paths/${path.id}`} className="block">
                <Panel>
                  <PanelBody>
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium">{path.title}</span>
                      <span className="text-sm text-muted-foreground">
                        {path.passed} of {path.steps} steps passed
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {now ? `Working on: ${now}` : "Every step is passed."}
                      {path.team_name ? ` · ${path.team_name}` : ""}
                    </p>
                  </PanelBody>
                </Panel>
              </Link>
            );
          })
        )}
      </section>
    </div>
  );
}
