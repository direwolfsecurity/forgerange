"use client";

// Home, for a teacher whose ForgeRange is new: the first steps, ticked off as
// they get done. Servers and players can be done in either order.

import Link from "next/link";
import { Check } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { GettingStarted as Steps } from "@/lib/api/gettingStarted";

interface Row {
  title: string;
  done: boolean;
  help: string;
  links: { href: string; label: string }[];
}

function rows(s: Steps): Row[] {
  const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
  return [
    { title: "Install ForgeRange and sign in", done: true, help: "You are here.", links: [] },
    {
      title: "Add a server",
      done: s.has_server,
      help: s.can_add_server
        ? "A Proxmox server for Practice labs, or for a student team. ForgeRange sets it up."
        : "The person who runs this ForgeRange does this part.",
      links: s.can_add_server ? [{ href: "/admin/proxmox", label: "Proxmox" }] : [],
    },
    {
      title: "Create a class and import the player list",
      done: s.classes > 0 && s.players > 0,
      help: `Now: ${count(s.classes, "class", "classes")}, ${count(s.players, "player", "players")}.`,
      links: [
        { href: "/admin/classes", label: "Classes" },
        { href: "/admin/users", label: "Players" },
      ],
    },
    {
      title: "Make teams, and give each one its server",
      done: s.teams_with_server > 0,
      help: `Now: ${count(s.teams, "team", "teams")}, ${s.teams_with_server} with a server. Only using Practice labs? Then skip this one.`,
      links: [{ href: "/admin/teams", label: "Teams" }],
    },
  ];
}

export function isFinished(s: Steps): boolean {
  return rows(s).every((r) => r.done);
}

export function GettingStarted({ steps, onHide }: { steps: Steps; onHide: () => void }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-6">
      <div>
        <h1 className="text-2xl font-semibold">Getting started</h1>
        <p className="mt-1 text-sm text-muted-foreground">Steps 2 and 3 can be done in either order.</p>
      </div>
      <ol className="divide-y rounded-md border">
        {rows(steps).map((r, i) => (
          <li key={r.title} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <span
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded border text-sm"
              aria-label={r.done ? "Done" : `Step ${i + 1}`}
            >
              {r.done ? <Check className="h-4 w-4" /> : i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <div className={r.done ? "text-muted-foreground" : "font-medium"}>{r.title}</div>
              <p className="text-sm text-muted-foreground">{r.help}</p>
            </div>
            {r.links.map((l) => (
              <Button key={l.href} size="sm" variant={r.done ? "outline" : "default"} asChild>
                <Link href={l.href}>{l.label}</Link>
              </Button>
            ))}
          </li>
        ))}
      </ol>
      <Button variant="ghost" onClick={onHide}>
        Hide this list and go to Progress
      </Button>
    </div>
  );
}
