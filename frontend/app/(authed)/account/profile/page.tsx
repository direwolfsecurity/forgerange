"use client";

// My account: who I am, my team(s) with their hardware and servers (and
// whether each is answering), and changing my own password. Every
// logged-in person can open it.

import { useCallback, useEffect, useState } from "react";
import { TeamDevices } from "@/components/range/TeamDevices";
import { RangeStatusStrip } from "@/components/range/RangeStatusStrip";
import { MyDefenseCard } from "@/components/defense/MyDefenseCard";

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
    <div className="p-6 space-y-8 max-w-6xl">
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
        <RangeStatusStrip />
        <MyDefenseCard />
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
              <TeamDevices
                teamId={t.team_id}
                items={t.equipment}
                emptyText="No equipment on this team yet."
              />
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
