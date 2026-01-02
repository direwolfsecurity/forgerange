"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadOrgs } from "@/lib/capabilities/orgs";
import { canReadTeams } from "@/lib/capabilities/teams";
import { canReadUsers } from "@/lib/capabilities/directory";


import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";

import type { Organization, Team, User, TeamMember } from "@/lib/types";

/* ======================================================
 * Types (UI-only aggregates)
 * ====================================================== */

type OrgView = {
  org: Organization;
  teams: TeamView[];
  unassignedUsers: User[];
};

type TeamView = {
  team: Team;
  members: TeamMember[];
};

/* ======================================================
 * Page
 * ====================================================== */

export default function AdminOrgsPage() {
  const { capabilities } = useAppShell();

  const canRead = canReadOrgs(capabilities);
  const canReadTeamsFlag = canReadTeams(capabilities);
  const canReadUsersFlag = canReadUsers(capabilities);

  const [orgs, setOrgs] = useState<OrgView[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  /* --------------------------------------------------
   * Load org structure
   * -------------------------------------------------- */

  async function load() {
    if (!canRead) return;

    setLoading(true);
    setError(null);

    try {
      const orgList = await api.listOrgs();
      const teamList = canReadTeamsFlag ? await api.listTeams() : [];
      const userList = canReadUsersFlag ? await api.listUsers() : [];

      const teamMembersByTeam = new Map<string, TeamMember[]>();

      // Load members per team (fan-out, but bounded by org size)
      for (const team of teamList ?? []) {
        const members = await api.listTeamMembers(team.id);
        teamMembersByTeam.set(team.id, members ?? []);
      }

      const views: OrgView[] = (orgList ?? []).map((org) => {
        const orgTeams = (teamList ?? []).filter(
          (t) => t.org_id === org.id
        );

        const teamViews: TeamView[] = orgTeams.map((team) => ({
          team,
          members: teamMembersByTeam.get(team.id) ?? [],
        }));

        const assignedUserIds = new Set(
          teamViews.flatMap((tv) =>
            tv.members.map((m) => m.user_id)
          )
        );

        const unassignedUsers = (userList ?? []).filter(
          (u) =>
            u.org_id === org.id &&
            !assignedUserIds.has(u.id)
        );

        return {
          org,
          teams: teamViews,
          unassignedUsers,
        };
      });

      setOrgs(views);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load organizations"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [canRead]);

  /* --------------------------------------------------
   * Guards
   * -------------------------------------------------- */

  if (!canRead) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        You do not have permission to view organizations.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Loading organizations…
      </div>
    );
  }

  /* --------------------------------------------------
   * Render
   * -------------------------------------------------- */

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">
          Organizations
        </h1>
        <p className="text-sm text-muted-foreground">
          Structural overview of organizations, teams, and users.
        </p>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}

      <Accordion
        type="multiple"
        className="space-y-2"
      >
        {orgs.map(({ org, teams, unassignedUsers }) => (
          <AccordionItem
            key={org.id}
            value={org.id}
            className="border rounded-md"
          >
            <AccordionTrigger className="px-4 py-3">
              <div className="flex w-full items-center justify-between pr-4">
                <span className="font-medium">
                  {org.name}
                </span>
                <span className="text-sm text-muted-foreground">
                  {teams.length} teams ·{" "}
                  {teams.reduce(
                    (sum, t) => sum + t.members.length,
                    0
                  ) + unassignedUsers.length}{" "}
                  users
                </span>
              </div>
            </AccordionTrigger>

            <AccordionContent className="px-4 py-4 space-y-6">
              {/* Teams */}
              <div className="space-y-3">
                <h3 className="text-sm font-semibold">
                  Teams
                </h3>

                {teams.length === 0 && (
                  <div className="text-sm text-muted-foreground">
                    No teams in this organization.
                  </div>
                )}

                {teams.map(({ team, members }) => (
                  <div
                    key={team.id}
                    className="rounded-md border p-3"
                  >
                    <div className="flex items-center justify-between">
                      <div className="font-medium">
                        {team.name}
                        <span className="ml-2 text-sm text-muted-foreground">
                          ({members.length} members)
                        </span>
                      </div>

                      <Link
                        href={`/admin/teams/${team.id}/members`}
                      >
                        <Button
                          size="sm"
                          variant="outline"
                        >
                          View Members
                        </Button>
                      </Link>
                    </div>

                    {members.length > 0 && (
                      <ul className="mt-2 space-y-1 text-sm">
                        {members.map((m) => (
                          <li
                            key={m.id}
                            className="flex justify-between"
                          >
                            <span>
                              {m.user.username}
                            </span>
                            <span className="text-muted-foreground">
                              {m.team_role?.name ??
                                m.user.role}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>

              {/* Unassigned Users */}
              <div className="space-y-2">
                <h3 className="text-sm font-semibold">
                  Unassigned Users
                </h3>

                {unassignedUsers.length === 0 && (
                  <div className="text-sm text-muted-foreground">
                    All users are assigned to teams.
                  </div>
                )}

                {unassignedUsers.length > 0 && (
                  <ul className="rounded-md border divide-y text-sm">
                    {unassignedUsers.map((u) => (
                      <li
                        key={u.id}
                        className="flex items-center justify-between px-3 py-2"
                      >
                        <span>
                          {u.username}
                        </span>
                        <span className="text-muted-foreground">
                          {u.role}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </AccordionContent>
          </AccordionItem>
        ))}
      </Accordion>
    </div>
  );
}
