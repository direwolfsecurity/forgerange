"use client";

// My account: who I am, my team(s) and the range equipment each has, and
// changing my own password. Every logged-in person can open it.

import { useCallback, useEffect, useState } from "react";
import { ManageLink, SshLinksHelp } from "@/components/range/ManageLink";

import { api } from "@/lib/api";
import type { MyTeam } from "@/lib/api/teamEquipment";
import { WHEN_LABEL, classDates, type MyClass } from "@/lib/api/classes";
import { useAppShell } from "@/components/shell/AppShellContext";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { PasswordForm } from "@/components/account/PasswordForm";
import { AvatarPicker, PersonPicture } from "@/components/account/AvatarPicker";

export default function MyAccountPage() {
  const { me } = useAppShell();
  const [teams, setTeams] = useState<MyTeam[] | null>(null);
  const [classes, setClasses] = useState<MyClass[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTeams((await api.myTeams()) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your teams");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    api
      .listMyClasses()
      .then((c) => setClasses(c ?? []))
      .catch(() => setClasses([]));
  }, []);

  // A new picture: reload the team list so my own entry shows it too.
  useEffect(() => {
    const reload = () => void load();
    window.addEventListener("forgerange:me-changed", reload);
    return () => window.removeEventListener("forgerange:me-changed", reload);
  }, [load]);

  return (
    <div className="p-6 space-y-8 max-w-4xl">
      <div>
        <h1 className="text-2xl font-semibold">My account</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Signed in as <span className="font-comp-mono">{me.username}</span>
        </p>
      </div>

      <section className="space-y-3">
        <SectionHead label="Profile" />
        <div className="space-y-1">
          <p className="text-xs uppercase tracking-wide text-comp-text-dim">Handle</p>
          <p className="font-comp-mono text-lg">{me.username}</p>
          <p className="text-xs text-comp-text-dim">
            Your handle is fixed: your scores and history are kept under it. Ask your teacher if
            it has to change.
          </p>
        </div>
        <AvatarPicker username={me.username} avatarUrl={me.avatar_url} />
      </section>

      <section className="space-y-3">
        <SectionHead label="My team" count={teams?.length} />
        {error && <p className="text-sm text-destructive">{error}</p>}
        {teams && teams.length === 0 && (
          <p className="text-sm text-muted-foreground">
            You are not on a team yet. Your teacher puts you on one.
          </p>
        )}
        {teams?.map((t) => (
          <Panel key={t.team_id}>
            <PanelBody className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold">{t.name}</h2>
                {t.people && t.people.length > 0 ? (
                  <ul className="mt-2 flex flex-wrap gap-3">
                    {t.people.map((p) => (
                      <li key={p.username} className="flex items-center gap-2 text-sm">
                        <PersonPicture username={p.username} avatarUrl={p.avatar_url} size={28} />
                        <span className="font-comp-mono">{p.username}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-comp-text-dim">
                    Members: {t.members.join(", ") || "—"}
                  </p>
                )}
              </div>
              {t.equipment.length === 0 ? (
                <p className="text-sm text-comp-text-dim">No equipment on this team yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs uppercase tracking-wide text-comp-text-dim">
                      <tr className="border-b border-comp-line">
                        <th className="py-2 pr-4">Device</th>
                        <th className="py-2 pr-4">What</th>
                        <th className="py-2 pr-4">Your network</th>
                        <th className="py-2 pr-4">Manage it at</th>
                      </tr>
                    </thead>
                    <tbody>
                      {t.equipment.map((e) => (
                        <tr key={e.id} className="border-b border-comp-line last:border-0">
                          <td className="py-2 pr-4 font-medium">{e.name}</td>
                          <td className="py-2 pr-4 text-comp-text-dim">
                            {e.platform ?? e.kind}
                          </td>
                          <td className="py-2 pr-4 font-comp-mono">{e.seat_network ?? "—"}</td>
                          <td className="py-2 pr-4 font-comp-mono">
                            <ManageLink kind={e.kind} address={e.mgmt_address} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <SshLinksHelp className="mt-2 text-comp-text-dim" />
                </div>
              )}
            </PanelBody>
          </Panel>
        ))}
      </section>

      {classes.length > 0 && (
        <section className="space-y-3">
          <SectionHead label="My classes" count={classes.length} />
          <ul className="space-y-1 text-sm">
            {classes.map((c) => (
              <li key={c.id} className={c.when === "past" ? "text-comp-text-dim" : ""}>
                <span className="font-medium">{c.name}</span>
                <span className="text-comp-text-dim">
                  {" "}
                  · {classDates(c)} · {WHEN_LABEL[c.when]}
                  {c.my_role === "instructor" ? " · you teach it" : c.instructors.length ? ` · ${c.instructors.join(", ")}` : ""}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-3">
        <SectionHead label="Password" />
        <PasswordForm />
      </section>
    </div>
  );
}
