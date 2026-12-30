"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Plus } from "lucide-react";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import type { Event } from "@/lib/api/events";
import {
  Panel,
  PanelHeader,
  PanelBody,
  SectionHead,
  StatusPill,
  PhaseStepper,
} from "@/components/competition";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function canManageEvent(
  event: Pick<Event, "org_id">,
  me: { org_id: string },
  capabilities: string[]
): boolean {
  if (capabilities.includes("*")) return true;
  if (event.org_id === null) return false; // platform events: super_admin only
  return capabilities.includes("event:manage") && event.org_id === me.org_id;
}

export default function EventsListPage() {
  const router = useRouter();
  const { me, capabilities } = useAppShell();

  const canRead = capabilities.includes("*") || capabilities.includes("event:read");
  const canCreate =
    capabilities.includes("*") ||
    (capabilities.includes("event:manage") && Boolean(me.org_id));

  const [events, setEvents] = useState<Event[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  function load() {
    setLoading(true);
    api
      .listEvents()
      .then((data) => setEvents(data ?? []))
      .catch(() => setError("Failed to load events"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    if (!canRead) {
      setLoading(false);
      return;
    }
    void load();
  }, [canRead]);

  async function handleCreate() {
    if (!name.trim()) return;
    setSaving(true);
    setFormError(null);
    try {
      const created = await api.createEvent({
        name: name.trim(),
        // Platform admin creating without org context makes a platform
        // event (org_id undefined -> null); org users always create their
        // own org's event, mirroring _assert_can_manage_event server-side.
        org_id: me.org_id || undefined,
      });
      setCreateOpen(false);
      setName("");
      router.push(`/events/${created.id}`);
    } catch (err: unknown) {
      setFormError(err instanceof Error ? err.message : "Failed to create event");
    } finally {
      setSaving(false);
    }
  }

  if (!canRead) {
    return (
      <div className="mx-auto max-w-2xl p-8">
        <Panel>
          <PanelBody>
            <p className="font-comp-body text-comp-text-dim">
              You don&apos;t have access to view events.
            </p>
          </PanelBody>
        </Panel>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-8">
      <div className="flex items-center justify-between">
        <h1 className="font-comp-display text-2xl text-comp-text">Events</h1>
        {canCreate && (
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="w-4 h-4 mr-1" />
            New Event
          </Button>
        )}
      </div>

      {error && (
        <Panel>
          <PanelBody>
            <p className="font-comp-mono text-sm text-comp-signal">{error}</p>
          </PanelBody>
        </Panel>
      )}

      {loading ? (
        <p className="font-comp-mono text-sm text-comp-text-dim">Loading…</p>
      ) : events.length === 0 ? (
        <Panel>
          <PanelBody>
            <p className="font-comp-body text-comp-text">
              No events yet — start one to bring teams together.
            </p>
          </PanelBody>
        </Panel>
      ) : (
        <div className="space-y-3">
          <SectionHead label="All Events" count={events.length} />
          {events.map((event) => (
            <Link key={event.id} href={`/events/${event.id}`}>
              <Panel className="hover:border-comp-line-strong transition-colors">
                <PanelHeader>
                  <span className="font-comp-body font-medium text-comp-text">
                    {event.name}
                  </span>
                  <div className="flex items-center gap-2">
                    {event.org_id === null && (
                      <span className="font-comp-mono text-[11px] uppercase tracking-wide text-comp-text-faint">
                        Platform
                      </span>
                    )}
                    {event.is_active && <StatusPill variant="live" />}
                    {canManageEvent(event, me, capabilities) && (
                      <span className="font-comp-mono text-[11px] uppercase tracking-wide text-comp-telemetry">
                        Manage
                      </span>
                    )}
                  </div>
                </PanelHeader>
                <PanelBody>
                  <PhaseStepper phase={event.phase} />
                </PanelBody>
              </Panel>
            </Link>
          ))}
        </div>
      )}

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New Event</DialogTitle>
          </DialogHeader>

          <div className="space-y-3 py-2">
            <div>
              <Label htmlFor="event-name">Name</Label>
              <Input
                id="event-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Spring Regional CTF"
              />
            </div>
            {formError && (
              <p className="text-sm text-destructive">{formError}</p>
            )}
          </div>

          <DialogFooter>
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleCreate} disabled={saving || !name.trim()}>
              {saving ? "Creating…" : "Create"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
