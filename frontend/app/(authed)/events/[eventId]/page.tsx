"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import type { Event } from "@/lib/api/events";
import type { EventTeam } from "@/lib/api/eventTeams";
import type { Team } from "@/lib/types";
import {
  Panel,
  PanelBody,
  SectionHead,
  StatusPill,
  ActRail,
  HexBadge,
  DimensionStrip,
} from "@/components/competition";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Plus } from "lucide-react";

function canManageEvent(
  event: Pick<Event, "org_id"> | null,
  meOrgId: string,
  capabilities: string[]
): boolean {
  if (!event) return false;
  if (capabilities.includes("*")) return true;
  if (event.org_id === null) return false; // platform events: super_admin only
  return capabilities.includes("event:manage") && event.org_id === meOrgId;
}

export default function EventDetailPage() {
  const params = useParams();
  const eventId =
    typeof params.eventId === "string" ? params.eventId : undefined;

  const { me, capabilities } = useAppShell();

  const [event, setEvent] = useState<Event | null>(null);
  const [eventTeams, setEventTeams] = useState<EventTeam[]>([]);
  const [teamsById, setTeamsById] = useState<Record<string, Team>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [enrollOpen, setEnrollOpen] = useState(false);
  const [selectedTeamId, setSelectedTeamId] = useState("");
  const [enrolling, setEnrolling] = useState(false);
  const [enrollError, setEnrollError] = useState<string | null>(null);

  async function load() {
    if (!eventId) return;
    setLoading(true);
    setError(null);

    try {
      const [ev, links, teams] = await Promise.all([
        api.getEvent(eventId),
        api.listEventTeams(eventId),
        api.listTeams(),
      ]);
      setEvent(ev);
      setEventTeams(links ?? []);
      setTeamsById(Object.fromEntries((teams ?? []).map((t) => [t.id, t])));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load event");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [eventId]);

  // The backend says whether this person runs the defense scoring here.
  const [defenseManage, setDefenseManage] = useState(false);
  useEffect(() => {
    if (!eventId) return;
    let stop = false;
    api
      .getDefense(eventId)
      .then((d) => {
        if (!stop) setDefenseManage(d.can_manage);
      })
      .catch(() => {
        if (!stop) setDefenseManage(false);
      });
    return () => {
      stop = true;
    };
  }, [eventId]);

  const canManage = canManageEvent(event, me.org_id, capabilities);

  // Not the enforcement — the backend rejects the real violations regardless
  // (event_teams.py: org-scoped events require a same-org team). This just
  // avoids offering an obviously-wrong choice in the picker.
  const enrolledTeamIds = new Set(eventTeams.map((et) => et.team_id));
  const candidateTeams = Object.values(teamsById).filter((t) => {
    if (enrolledTeamIds.has(t.id)) return false;
    if (event && event.org_id !== null && t.org_id !== event.org_id) return false;
    return true;
  });

  async function handleEnroll() {
    if (!eventId || !selectedTeamId) return;
    setEnrolling(true);
    setEnrollError(null);
    try {
      await api.enrollTeam(eventId, { team_id: selectedTeamId });
      setEnrollOpen(false);
      setSelectedTeamId("");
      await load();
    } catch (err) {
      setEnrollError(
        err instanceof Error ? err.message : "Failed to enroll team"
      );
    } finally {
      setEnrolling(false);
    }
  }

  if (loading) {
    return (
      <p className="font-comp-mono text-sm text-comp-text-dim p-8">
        Loading…
      </p>
    );
  }

  if (error || !event) {
    return (
      <div className="mx-auto max-w-3xl p-8">
        <Panel>
          <PanelBody>
            <p className="font-comp-mono text-sm text-comp-signal">
              {error ?? "Event not found"}
            </p>
          </PanelBody>
        </Panel>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-8">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="font-comp-display text-2xl text-comp-text">
            {event.name}
          </h1>
          {event.description && (
            <p className="font-comp-body text-sm text-comp-text-dim mt-1">
              {event.description}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          {event.org_id === null && (
            <span className="font-comp-mono text-[11px] uppercase tracking-wide text-comp-text-faint">
              Platform
            </span>
          )}
          {event.is_active && <StatusPill variant="live" />}
          <Link
            href={`/events/${event.id}/board`}
            className="font-comp-mono text-xs uppercase tracking-wide text-comp-text-dim hover:text-comp-text border border-comp-line rounded px-2 py-1"
          >
            Scoreboard
          </Link>
          {defenseManage && (
            <Link
              href={`/events/${event.id}/defense`}
              className="font-comp-mono text-xs uppercase tracking-wide text-comp-text-dim hover:text-comp-text border border-comp-line rounded px-2 py-1"
            >
              Defense scoring
            </Link>
          )}
        </div>
      </div>

      <Panel>
        <PanelBody>
          <ActRail phase={event.phase} />
        </PanelBody>
      </Panel>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <SectionHead
            label="Enrolled Teams"
            count={eventTeams.length}
            className="flex-1"
          />
          {canManage && (
            <Button
              size="sm"
              variant="outline"
              className="ml-3"
              onClick={() => setEnrollOpen(true)}
            >
              <Plus className="w-4 h-4 mr-1" />
              Enroll Team
            </Button>
          )}
        </div>
        <Panel>
          <PanelBody>
            {eventTeams.length === 0 ? (
              <p className="font-comp-body text-sm text-comp-text-dim">
                No teams enrolled yet.
              </p>
            ) : (
              <div className="flex flex-wrap gap-3">
                {eventTeams.map((et) => {
                  const team = teamsById[et.team_id];
                  return (
                    <div
                      key={et.id}
                      className="flex flex-col items-center gap-1.5"
                    >
                      <HexBadge
                        teamId={et.team_id}
                        teamName={team?.name ?? "Unknown"}
                        color={team?.color}
                      />
                      <span className="font-comp-mono text-[11px] text-comp-text-dim">
                        {team?.name ?? et.team_id.slice(0, 8)}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}
          </PanelBody>
        </Panel>
      </div>

      <div className="space-y-3">
        <SectionHead label="Dimensions" />
        <Panel alt>
          <PanelBody>
            <DimensionStrip />
          </PanelBody>
        </Panel>
      </div>

      <Dialog open={enrollOpen} onOpenChange={setEnrollOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Enroll a Team</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            {candidateTeams.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No eligible teams to enroll.
              </p>
            ) : (
              <div className="space-y-1">
                <Label>Team</Label>
                <select
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={selectedTeamId}
                  onChange={(e) => setSelectedTeamId(e.target.value)}
                  disabled={enrolling}
                >
                  <option value="">Select a team…</option>
                  {candidateTeams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {enrollError && (
              <p className="text-sm text-destructive">{enrollError}</p>
            )}
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setEnrollOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={handleEnroll}
              disabled={enrolling || !selectedTeamId}
            >
              {enrolling ? "Enrolling…" : "Enroll"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
