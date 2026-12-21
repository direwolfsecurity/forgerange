"use client";

// My team: my team(s), who is on them, their hardware and servers (and
// whether each is answering), range status and my defense score.
// My account (handle, picture, password, classes) is its own page.

import { useCallback, useEffect, useState } from "react";
import { TeamDevices } from "@/components/range/TeamDevices";
import { RangeStatusStrip } from "@/components/range/RangeStatusStrip";
import { MyDefenseCard } from "@/components/defense/MyDefenseCard";

import { api } from "@/lib/api";
import type { MyTeam } from "@/lib/api/teamEquipment";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { PersonPicture } from "@/components/account/AvatarPicker";

export default function MyTeamPage() {
  const [teams, setTeams] = useState<MyTeam[] | null>(null);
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

  // A new picture: reload the team list so my own entry shows it too.
  useEffect(() => {
    const reload = () => void load();
    window.addEventListener("forgerange:me-changed", reload);
    return () => window.removeEventListener("forgerange:me-changed", reload);
  }, [load]);

  return (
    <div className="p-6 space-y-8 max-w-6xl">
      <h1 className="text-2xl font-semibold">My team</h1>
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

    </div>
  );
}
