"use client";

// White cell: the event's flags and questions. ForgeRange makes each flag. On a
// box of a Proxmox server with the flag helper it also puts it there, changes it
// and puts it back. A box that ran dw-register does that itself when the helper
// can't. On any other box someone does it by hand.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, FlagAlert, FlagServer, Objective, ObjectiveBody } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SELECT = "w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text";
const NOBODY = "none";

type What = "pair" | "root" | "user" | "fixed";
const BY_HAND = "hand";
const REFRESH_MS = 20_000;
const POINTS = { root: 50, user: 25, fixed: 5 };

const STATE: Record<Objective["box_state"], string> = {
  by_hand: "Put there by hand",
  new: "Waiting for the helper, up to a minute",
  ok: "On the box",
  off: "The box is off",
  gone: "The box is no longer on that server",
  no_agent: "The VM's guest agent isn't answering",
  failed: "Could not be written",
  silent: "The server's flag helper isn't answering",
};

// For a registered box, which has no helper.
const ITSELF: Partial<typeof STATE> = {
  new: "Waiting for the box to call, up to two minutes",
  gone: "The box is no longer in the inventory",
  silent: "The box has stopped calling",
};

// Why the box itself isn't filling in for the helper.
const BACKUP: Record<NonNullable<Objective["box_key"]>, string> = {
  unregistered: "No backup: the box hasn't run dw-register",
  none: "No backup: the box has no flag key",
  open: "Now run dw-register on the box, within 30 minutes",
  yes: "The box has a key and should take over within two minutes",
};

const KINDS: Record<string, string> = { lxc: "container", qemu: "VM", vm: "VM", container: "container", pi: "Pi" };

const TROUBLE: Record<FlagAlert["kind"], string> = {
  deleted: "was deleted",
  changed: "was changed",
  old: "was an older one (was the box rolled back?)",
  rights: "had its file permissions changed",
};

const clock = (at: string) => new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function BoxState({ objective: o }: { objective: Objective }) {
  const bad = !["by_hand", "new", "ok"].includes(o.box_state);
  const itself = o.path !== null && o.vmid === null;
  return (
    <div className="text-xs">
      <div className={bad ? "text-destructive" : ""}>{(itself && ITSELF[o.box_state]) || STATE[o.box_state]}</div>
      {o.box_via === "box" && (
        <div className="text-comp-text-dim">
          The box says so itself{o.helper_state && `. ${STATE[o.helper_state]}`}
        </div>
      )}
      {o.box_key === "open" && <div className="text-comp-signal">{BACKUP.open}</div>}
      {bad && o.vmid !== null && o.box_key !== null && o.box_key !== "open" && (
        <div className="text-comp-text-dim">{BACKUP[o.box_key]}</div>
      )}
      {o.path && <div className="font-comp-mono text-comp-text-dim">{o.path}</div>}
      {o.box_state === "failed" && o.box_detail && <div className="break-words text-comp-text-dim">{o.box_detail}</div>}
      {bad && o.next_flag_waiting && <div className="text-comp-text-dim">The flag shown here still counts.</div>}
      {o.box_checked_at && <div className="text-comp-text-faint">Checked {clock(o.box_checked_at)}</div>}
    </div>
  );
}

function said(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong";
}

export function ObjectivesPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [items, setItems] = useState<Objective[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [what, setWhat] = useState<What>("pair");
  const [team, setTeam] = useState("");
  const [box, setBox] = useState("");
  const [servers, setServers] = useState<FlagServer[]>([]);
  const [alerts, setAlerts] = useState<FlagAlert[]>([]);
  // "SERVER VMID", or BY_HAND
  const [target, setTarget] = useState("");
  const [question, setQuestion] = useState("");
  const [answers, setAnswers] = useState("");
  const [points, setPoints] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, where, trouble] = await Promise.all([
        api.listObjectives(eventId),
        api.listFlagServers(eventId),
        api.listFlagAlerts(eventId),
      ]);
      setItems(list.filter((o) => o.kind !== "blue"));
      setServers(where);
      setAlerts(trouble);
    } catch (err) {
      setError(said(err));
    }
  }, [eventId]);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  const theirs = servers.filter((s) => s.team_id === (team === NOBODY ? null : team));
  const choices = theirs.flatMap((s) => s.boxes.map((b) => ({ ...b, server: s, key: `${s.asset_id} ${b.vmid ?? ""}` })));
  const proxmox = theirs.filter((s) => s.helper !== "box");
  const onServer = what !== "fixed" && choices.length > 0;
  const chosen = onServer ? choices.find((c) => c.key === target) : undefined;
  const byHand = !onServer || target === BY_HAND;
  const noHelper = items !== null && what !== "fixed" && team !== "" && team !== NOBODY && !choices.some((c) => c.vmid !== null);

  async function run(work: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(said(err));
    } finally {
      await load();
      setBusy(false);
    }
  }

  function bodies(): ObjectiveBody[] {
    const common = { team_id: team === NOBODY ? null : team, box: chosen && !byHand ? chosen.name : box.trim() };
    if (what === "fixed") {
      return [{
        ...common, kind: "fixed", question: question.trim(), shown: true,
        points: points.trim() === "" ? POINTS.fixed : Number(points),
        answers: answers.split("\n").map((a) => a.trim()).filter(Boolean),
      }];
    }
    const levels = what === "pair" ? (["user", "root"] as const) : [what];
    return levels.map((level) => ({
      ...common, kind: "flag", question: level === "root" ? "Root flag" : "User flag", shown: false, answers: [],
      ...(chosen ? { asset_id: chosen.server.asset_id, vmid: chosen.vmid ?? undefined, place: level } : {}),
      points: what === "pair" || points.trim() === "" ? POINTS[level] : Number(points),
    }));
  }

  async function add() {
    await run(async () => {
      for (const body of bodies()) await api.addObjective(eventId, body);
      setBox("");
      setTarget("");
      setQuestion("");
      setAnswers("");
      setPoints("");
    });
  }

  const ready = team !== "" && (what === "fixed" ? question.trim().length >= 3 && answers.trim() !== "" : chosen !== undefined || (byHand && box.trim() !== ""));
  const ended = defense.state === "ended";

  return (
    <div className="space-y-4">
      <p className="text-sm text-comp-text-dim">
        ForgeRange makes each flag. On a server with the flag helper it also puts the flag on the box, changes it every
        round and within about five minutes of a capture, and puts it back if someone deletes it. When the helper
        can&apos;t, a box that ran dw-register does the same itself. Players can submit any flag
        they find. Questions for red, such as &ldquo;Which version is the web app?&rdquo;, appear in the red teams&apos;
        list, and answering one costs the blue team nothing.
      </p>

      {!ended && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-1">
              <Label htmlFor="ob-what">Add</Label>
              <select id="ob-what" className={SELECT} value={what} onChange={(e) => setWhat(e.target.value as What)}>
                <option value="pair">A user flag and a root flag</option>
                <option value="user">A user flag</option>
                <option value="root">A root flag</option>
                <option value="fixed">A question for red</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ob-team">Whose box</Label>
              <select id="ob-team" className={SELECT} value={team} onChange={(e) => {
                setTeam(e.target.value);
                setTarget("");
              }}>
                <option value="">Choose…</option>
                {defense.teams.map((t) => (
                  <option key={t.team_id} value={t.team_id}>{t.name}</option>
                ))}
                <option value={NOBODY}>Nobody&apos;s (no blue team loses)</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor={onServer ? "ob-target" : "ob-box"}>Box</Label>
              {onServer && (
                <select id="ob-target" className={SELECT} value={target} onChange={(e) => setTarget(e.target.value)}>
                  <option value="">Choose…</option>
                  {choices.map((c) => (
                    <option key={c.key} value={c.key}>
                      {c.name} ({KINDS[c.kind] ?? "server"} {c.vmid ?? "that fetches its own flags"}
                      {c.vmid !== null && proxmox.length > 1 && ` on ${c.server.name}`}
                      {!c.running && (c.vmid !== null ? ", off" : ", not calling now")}
                      {c.hidden && ", hidden from students"})
                    </option>
                  ))}
                  <option value={BY_HAND}>Another box, by hand</option>
                </select>
              )}
              {byHand && (
                <Input id="ob-box" aria-label="Name of the box" value={box} maxLength={120} placeholder="www"
                       onChange={(e) => setBox(e.target.value)} />
              )}
            </div>
            <div className="space-y-1">
              <Label htmlFor="ob-points">Points</Label>
              <Input id="ob-points" type="number" min={0} max={1000} disabled={what === "pair"}
                     value={what === "pair" ? "" : points}
                     placeholder={what === "pair" ? `${POINTS.user} and ${POINTS.root}` : String(POINTS[what])}
                     onChange={(e) => setPoints(e.target.value)} />
            </div>
          </div>
          {noHelper && (
            <p className="text-xs text-comp-text-dim">
              {proxmox.some((s) => s.helper !== "none")
                ? "This team's flag helper sees no VMs or containers yet."
                : "This team's Proxmox server has no flag helper, so only boxes that ran dw-register get their flags by themselves. On any other box you put the flag there, and only root should be able to read a root flag. A platform admin can install the helper under Admin > Proxmox."}
            </p>
          )}
          {what === "fixed" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="ob-question">Question</Label>
                <Input id="ob-question" value={question} maxLength={300} placeholder="What version is the web server?"
                       onChange={(e) => setQuestion(e.target.value)} />
                <p className="text-xs text-comp-text-faint">
                  The answer can be passed around, so keep the points low.
                </p>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ob-answers">Right answers, one per line</Label>
                <textarea id="ob-answers" rows={2} value={answers} onChange={(e) => setAnswers(e.target.value)}
                          className={SELECT} />
              </div>
            </div>
          )}
          <Button type="submit" size="sm" disabled={busy || !ready}>Add</Button>
        </form>
      )}

      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

      {alerts.length > 0 && (
        <section className="rounded border border-comp-line px-3 py-2 text-sm">
          <h3 className="font-medium">Flags someone touched</h3>
          <p className="text-xs text-comp-text-dim">
            Each one was put back and nobody lost points. It doesn&apos;t say who did it: that is for you to find out.
          </p>
          <ul className="mt-1 max-h-48 space-y-1 overflow-y-auto">
            {alerts.map((a) => (
              <li key={a.id}>
                <span className="font-comp-mono text-xs text-comp-text-dim">{clock(a.last_at)}</span>{" "}
                {a.team_name || "Nobody"} · {a.box}: the {a.question.toLowerCase()} {TROUBLE[a.kind]}
                {a.times > 1 && `, ${a.times} times since ${clock(a.first_at)}`}
              </li>
            ))}
          </ul>
        </section>
      )}

      {items && items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-comp-text-dim">
              <tr>
                <th className="py-1 pr-4">Team and box</th>
                <th className="py-1 pr-4">What</th>
                <th className="py-1 pr-4">Points</th>
                <th className="py-1 pr-4">Flag or answer now</th>
                <th className="py-1 pr-4">On the box</th>
                <th className="py-1 pr-4">Captured by</th>
                <th className="py-1" />
              </tr>
            </thead>
            <tbody>
              {items.map((o) => (
                <tr key={o.id} className="border-t border-comp-line align-top">
                  <td className="py-2 pr-4">{o.team_name || "Nobody"}{o.box && ` · ${o.box}`}</td>
                  <td className="py-2 pr-4">{o.question}</td>
                  <td className="py-2 pr-4 font-comp-mono">{o.points}</td>
                  <td className="py-2 pr-4 font-comp-mono text-xs break-all">{o.flag ?? o.answers.join(" / ")}</td>
                  <td className="py-2 pr-4">{o.kind === "flag" && <BoxState objective={o} />}</td>
                  <td className="py-2 pr-4">
                    {o.captured_by.length > 0 ? o.captured_by.join(", ") : <span className="text-comp-text-faint">no one yet</span>}
                  </td>
                  <td className="py-1 text-right">
                    {o.kind === "flag" && !ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              title={o.path ? "Change it now. The old one stays good for one more round." : "Replace it. The old one stays good for one more round."}
                              onClick={() => void run(() => api.newObjectiveFlag(eventId, o.id))}>
                        New flag
                      </Button>
                    )}
                    {!ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              title={o.shown ? "Players see this in their list" : "Players don't see this in their list"}
                              onClick={() => void run(() => api.updateObjective(eventId, o.id, { shown: !o.shown }))}>
                        {o.shown ? "Hide" : "Show to players"}
                      </Button>
                    )}
                    {!ended && (o.box_key === "none" || (o.box_key === "yes" && o.box_via !== "helper")) && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              title={(o.box_key === "yes" ? "Its key stops working now. " : "") + "Then run dw-register on the box within 30 minutes."}
                              onClick={() => void run(() => api.resetBoxKey(eventId, o.id))}>
                        {o.box_key === "yes" ? "Reset box key" : "Allow a box key"}
                      </Button>
                    )}
                    {o.captured_by.length === 0 && !ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              onClick={() => void run(() => api.deleteObjective(eventId, o.id))}>
                        Remove
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items && items.length === 0 && <p className="text-sm text-comp-text-dim">No flags or questions yet.</p>}
    </div>
  );
}
