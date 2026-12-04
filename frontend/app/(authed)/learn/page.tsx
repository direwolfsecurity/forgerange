"use client";

// Learn: activities in the browser (flash cards, packet capture exercises). Every pack can be
// done again as often as you like; your best and latest scores are kept.

import { useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import { LEVEL_LABEL, TYPE_LABEL, itemCount, type LearnPack } from "@/lib/api/learn";
import { Panel, PanelBody, SectionHead } from "@/components/competition";

function action(p: LearnPack): string {
  if (p.mine.open_attempt_id) return "Continue";
  if (p.mine.tries > 0) return "Again";
  return "Start";
}

/** Packs by type: flash cards first, then the rest. */
function groups(packs: LearnPack[]): [string, LearnPack[]][] {
  const order = Object.keys(TYPE_LABEL);
  const byType = new Map<string, LearnPack[]>();
  for (const p of packs) byType.set(p.type, [...(byType.get(p.type) ?? []), p]);
  const rank = (type: string) => (order.includes(type) ? order.indexOf(type) : order.length);
  return [...byType.entries()].sort(([a], [b]) => rank(a) - rank(b));
}

export default function LearnPage() {
  const [packs, setPacks] = useState<LearnPack[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listLearnPacks()
      .then((p) => setPacks(p ?? []))
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load activities"));
  }, []);

  return (
    <div className="p-6 space-y-6 max-w-5xl">
      <div>
        <h1 className="text-2xl font-semibold">Learn</h1>
        <p className="mt-1 text-sm text-comp-text-dim max-w-2xl">
          Flash cards, packet captures and other short activities. Do them as many times as you like: your best and latest
          scores are kept. Hands-on labs are under Practice; events are under Compete.
        </p>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {packs === null && !error && <p className="text-sm text-comp-text-dim">Loading…</p>}
      {packs?.length === 0 && (
        <p className="text-sm text-comp-text-dim">Nothing here yet. Your teacher adds activities in the Content library.</p>
      )}

      {packs &&
        groups(packs).map(([type, list]) => (
        <section key={type} className="space-y-3">
          <SectionHead label={TYPE_LABEL[type] ?? type} count={list.length} />
          <div className="grid gap-3 sm:grid-cols-2">
            {list.map((p) => (
              <Panel key={p.id}>
                <PanelBody className="flex h-full flex-col gap-2">
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="font-semibold">{p.title}</h2>
                    <span className="shrink-0 text-xs text-comp-text-dim">{LEVEL_LABEL[p.level]}</span>
                  </div>
                  <p className="text-sm text-comp-text-dim">{p.summary}</p>
                  <p className="text-xs text-comp-text-faint">
                    {itemCount(p.type, p.items)} · about {p.minutes} min
                  </p>
                  <div className="mt-auto flex items-center justify-between gap-2 pt-2">
                    <p className="text-xs text-comp-text-dim">
                      {p.mine.done ? (
                        <>
                          Best <span className="text-comp-text font-medium">{p.mine.best}%</span> · last {p.mine.latest}% ·{" "}
                          {p.mine.tries} {p.mine.tries === 1 ? "try" : "tries"}
                        </>
                      ) : p.mine.open_attempt_id ? (
                        "In progress"
                      ) : (
                        "Not tried yet"
                      )}
                    </p>
                    <Link
                      href={`/learn/${p.id}`}
                      className="rounded-sm border border-comp-line-strong px-3 py-1.5 text-sm hover:bg-comp-panel-alt"
                    >
                      {action(p)}
                    </Link>
                  </div>
                </PanelBody>
              </Panel>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
