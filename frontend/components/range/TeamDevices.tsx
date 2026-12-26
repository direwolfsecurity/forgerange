"use client";

// A team's devices in two lists, used on the instructor's team page and on
// a player's own team (My account):
//   Hardware: anything with a power plug (firewall, router, Proxmox host,
//             Raspberry Pi, PLC). A Pi or PLC that serves something shows
//             its services in its own row.
//   Servers and services: virtual machines and containers, with what they
//             run on, what they serve, and how they were added.
// Live status comes from the backend. Hardware: ForgeRange pings it. Servers
// and services: the service checker, which checks them from outside the
// team firewall (at the server's outside address). "Check my services" and
// each server's "Check" ask the checker to check now (unscored, once a
// minute per button).
// No green here: green means territory held, nothing else (design rule).
// Amber (signal) marks something partly up.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { DeviceService, Equipment, Live, TeamLive } from "@/lib/api/teamEquipment";
import { ManageLink, SshLinksHelp } from "@/components/range/ManageLink";
import { OpenAsInstructor } from "@/components/range/OpenAsInstructor";

const LIVE_EVERY_MS = 30_000;

const TYPE_LABEL: Record<string, string> = {
  firewall: "Firewall",
  router: "Router",
  switch: "Switch",
  hypervisor: "Proxmox host",
  pi: "Raspberry Pi",
  appliance: "Appliance",
  vm: "VM",
  container: "Container",
  other: "Other",
};

function typeLabel(kind: string): string {
  return TYPE_LABEL[kind] ?? kind;
}

function ago(iso: string | null | undefined): string {
  if (!iso) return "never";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} h ago`;
  return new Date(iso).toLocaleDateString([], { month: "short", day: "numeric" });
}

function liveTone(live: Live | undefined): string {
  if (!live) return "text-comp-text-faint";
  if (live.reach === "up") return "text-comp-telemetry";
  if (live.reach === "degraded") return "text-comp-signal";
  if (live.reach === "down") return "text-destructive";
  return "text-comp-text-faint";
}

function liveWhy(live: Live | undefined): string {
  if (!live) return "checking";
  const parts: string[] = [];
  if (live.level != null && live.max_level) parts.push(`level ${live.level} of ${live.max_level}`);
  if (live.problem) parts.push(live.problem);
  if (live.checked_at) parts.push(`checked ${ago(live.checked_at)}`);
  if (live.changed_at && live.reach !== "not_checked") parts.push(`${live.reach} since ${ago(live.changed_at)}`);
  if (parts.length === 0 && live.how) parts.push(`answered ${live.how}`);
  return parts.join(" · ");
}

function LiveText({ live, loading }: { live: Live | undefined; loading: boolean }) {
  if (!live) return <span className="text-comp-text-faint">{loading ? "Checking…" : "Unknown"}</span>;
  const text: Record<Live["reach"], string> = {
    up: "● Answering",
    degraded: "● Partly up",
    down: "● Not answering",
    not_checked: "Not checked yet",
    no_address: "No address",
  };
  return (
    <span className={`whitespace-nowrap ${liveTone(live)}`} title={liveWhy(live) || undefined}>
      {text[live.reach]}
      {live.regressed && <span className="ml-1 text-xs">(was up)</span>}
    </span>
  );
}

function ServiceChips({ services, live }: { services: DeviceService[]; live: TeamLive | null }) {
  return (
    <div className="flex flex-wrap gap-1">
      {services.map((s) => {
        const l = live?.services[s.id];
        const why =
          l?.reach === "not_checked" && !l.checked_at
            ? "not checked yet (UDP, switched off, or the checker hasn't got it)"
            : liveWhy(l);
        return (
          <span
            key={s.id}
            className="inline-flex items-center gap-1 rounded border border-comp-line-strong px-2 py-0.5 font-comp-mono text-xs"
            title={`${s.service} on ${s.address} ${s.proto}/${s.port}: ${live ? why : "checking"}`}
          >
            <span className={liveTone(l)}>●</span>
            {s.service} {s.proto}/{s.port}
          </span>
        );
      })}
    </div>
  );
}

export function TeamDevices({
  teamId,
  items,
  canSetHost = false,
  onItems,
  emptyText = "No equipment yet.",
}: {
  teamId: string;
  items: Equipment[];
  // Instructors: pick which Proxmox host a server runs on.
  canSetHost?: boolean;
  onItems?: (items: Equipment[]) => void;
  emptyText?: string;
}) {
  const [live, setLive] = useState<TeamLive | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState<string | null>(null);   // "all" or a server id
  const [opening, setOpening] = useState<Equipment | null>(null);
  const [checkNote, setCheckNote] = useState<string | null>(null);

  const loadLive = useCallback(async () => {
    try {
      setLive(await api.getTeamLive(teamId));
    } catch {
      setLive(null);
    } finally {
      setLoading(false);
    }
  }, [teamId]);

  // Check again when the device list changes, and once a minute.
  const deviceKey = items.map((i) => i.id).join(",");
  useEffect(() => {
    if (!deviceKey) return;
    void loadLive();
    const timer = setInterval(() => void loadLive(), LIVE_EVERY_MS);
    return () => clearInterval(timer);
  }, [loadLive, deviceKey]);

  const hardware = items.filter((i) => !i.is_server);
  const servers = items.filter((i) => i.is_server);
  const proxmoxHosts = hardware.filter((h) => h.kind === "hypervisor").map((h) => h.name);

  async function checkNow(server?: Equipment) {
    setChecking(server ? server.id : "all");
    setCheckNote(null);
    try {
      const done = await api.checkTeamNow(teamId, server?.id);
      let note = `Checked ${done.checked} service${done.checked === 1 ? "" : "s"}`;
      if (server) note += ` on ${server.name}`;
      if (done.inside_left_to_agent) note += `; ${done.inside_left_to_agent} inside service(s) wait for the team's agent`;
      setCheckNote(note + ".");
      await loadLive();
    } catch (err) {
      setCheckNote(err instanceof Error ? err.message : "Could not check now");
    } finally {
      setChecking(null);
    }
  }

  async function setHost(server: Equipment, host: string) {
    setError(null);
    try {
      const next = await api.setServerHost(teamId, server.id, host || null);
      if (next && onItems) onItems(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the host");
    }
  }

  function runsCell(h: Equipment) {
    const onIt = servers.filter((s) => s.runs_on === h.name);
    const services = h.services ?? [];
    if (onIt.length === 0 && services.length === 0) {
      return <span className="text-comp-text-faint">nothing</span>;
    }
    return (
      <div className="space-y-1">
        {onIt.length > 0 && (
          <div>
            {onIt.length} server{onIt.length === 1 ? "" : "s"}{" "}
            <span className="text-comp-text-dim">({onIt.map((s) => s.name).join(", ")})</span>
          </div>
        )}
        {services.length > 0 && <ServiceChips services={services} live={live} />}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {opening && <OpenAsInstructor assetId={opening.id} name={opening.name} onClose={() => setOpening(null)} />}
      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}

      <div className="space-y-2">
        <div>
          <h3 className="text-base font-semibold">Hardware</h3>
          <p className="text-sm text-comp-text-dim">
            The boxes with a power plug: firewalls, routers, Proxmox hosts, Raspberry Pis, PLCs.
          </p>
        </div>
        <div className="overflow-x-auto rounded-md border border-comp-line">
          <table className="w-full text-sm">
            <thead className="bg-comp-panel-alt text-left whitespace-nowrap">
              <tr>
                <th className="px-3 py-2">Device</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Seat network</th>
                <th className="px-3 py-2">Manage it at</th>
                <th className="px-3 py-2">Runs</th>
                <th className="px-3 py-2">Live</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {hardware.map((h) => (
                <tr key={h.id} className="border-t border-comp-line align-top">
                  <td className="px-3 py-2 whitespace-nowrap font-medium">{h.name}</td>
                  <td className="px-3 py-2 text-comp-text-dim">
                    {typeLabel(h.kind)}
                    {h.platform && <div className="text-xs text-comp-text-faint">{h.platform}</div>}
                  </td>
                  <td className="px-3 py-2 font-comp-mono">{h.seat_network ?? "—"}</td>
                  <td className="px-3 py-2 font-comp-mono">
                    <ManageLink kind={h.kind} address={h.mgmt_address} openUrl={canSetHost ? null : h.open_url} />
                    {canSetHost && h.open_url && (
                      <button
                        type="button"
                        className="mt-1 block font-sans text-xs underline whitespace-nowrap"
                        onClick={() => setOpening(h)}
                      >
                        Open as instructor
                      </button>
                    )}
                  </td>
                  <td className="px-3 py-2">{runsCell(h)}</td>
                  <td className="px-3 py-2">
                    <LiveText live={live?.devices[h.id]} loading={loading} />
                  </td>
                  <td className="px-3 py-2 text-comp-text-dim">{h.status.replace("_", " ")}</td>
                </tr>
              ))}
              {hardware.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-4 text-center text-comp-text-dim">
                    {emptyText}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      <div className="space-y-2">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold">Servers and services</h3>
            {live?.source === "checker" && items.length > 0 && (
              <button
                type="button"
                className="rounded border border-comp-line-strong px-3 py-1 text-sm hover:border-comp-telemetry disabled:opacity-50"
                disabled={checking !== null}
                onClick={() => void checkNow()}
              >
                {checking === "all" ? "Checking…" : "Check my services"}
              </button>
            )}
          </div>
          <p className="text-sm text-comp-text-dim">
            Virtual machines and containers, shown with the hardware they run on. The service
            checker tests every service listed here and above, from outside your firewall: it
            reaches a server at its outside address.
          </p>
          {checkNote && <p className="text-sm text-comp-text-dim">{checkNote}</p>}
          {live?.checker_error && (
            <p className="text-sm text-comp-signal">The service checker is not answering: {live.checker_error}</p>
          )}
        </div>
        <div className="overflow-x-auto rounded-md border border-comp-line">
          <table className="w-full text-sm">
            <thead className="bg-comp-panel-alt text-left whitespace-nowrap">
              <tr>
                <th className="px-3 py-2">Server</th>
                <th className="px-3 py-2">Runs on</th>
                <th className="px-3 py-2">Services</th>
                <th className="px-3 py-2">Marker</th>
                <th className="px-3 py-2">Added</th>
                <th className="px-3 py-2">Last check-in</th>
                <th className="px-3 py-2">Live</th>
              </tr>
            </thead>
            <tbody>
              {servers.map((s) => (
                <tr key={s.id} className="border-t border-comp-line align-top">
                  <td className="px-3 py-2">
                    <div className="whitespace-nowrap font-medium">{s.name}</div>
                    <div className="font-comp-mono text-xs">
                      <ManageLink kind={s.kind} address={s.mgmt_address} openUrl={s.open_url} />
                    </div>
                    {s.outside_address && s.outside_address !== s.mgmt_address && (
                      <div className="font-comp-mono text-xs text-comp-text-dim" title="Where the service checker reaches it">
                        outside {s.outside_address}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    {canSetHost && proxmoxHosts.length > 0 ? (
                      <select
                        aria-label={`What ${s.name} runs on`}
                        className="rounded border border-comp-line-strong bg-comp-panel px-2 py-1"
                        value={s.host ?? ""}
                        onChange={(e) => void setHost(s, e.target.value)}
                      >
                        <option value="">
                          {s.runs_on_guessed && s.runs_on ? `${s.runs_on} (only host)` : "Not known"}
                        </option>
                        {proxmoxHosts.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <div>{s.runs_on ?? <span className="text-comp-text-faint">not known</span>}</div>
                    )}
                    <div className="text-xs text-comp-text-dim">{typeLabel(s.kind)}</div>
                  </td>
                  <td className="px-3 py-2">
                    {(s.services ?? []).length > 0 ? (
                      <ServiceChips services={s.services ?? []} live={live} />
                    ) : (
                      <span className="text-comp-text-faint">none listed</span>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap font-comp-mono text-xs">{s.marker ?? "—"}</td>
                  <td className="px-3 py-2">
                    {s.added_by === "self_register" ? (
                      <span className="whitespace-nowrap rounded-full border border-comp-telemetry/50 px-2 py-0.5 text-xs text-comp-telemetry">
                        self-registered
                      </span>
                    ) : (
                      <span className="whitespace-nowrap rounded-full border border-comp-line-strong px-2 py-0.5 text-xs text-comp-text-dim">
                        added by hand
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {s.added_by === "self_register" ? (
                      ago(s.last_check_in)
                    ) : (
                      <span className="text-comp-text-faint">—</span>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <LiveText live={live?.devices[s.id]} loading={loading} />
                    {live?.source === "checker" && (s.services ?? []).length > 0 && (
                      <div>
                        <button
                          type="button"
                          className="mt-1 text-xs text-comp-text-dim underline hover:text-comp-telemetry disabled:opacity-50"
                          disabled={checking !== null}
                          onClick={() => void checkNow(s)}
                        >
                          {checking === s.id ? "Checking…" : "Check"}
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
              {servers.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-3 py-4 text-center text-comp-text-dim">
                    No servers yet. A server shows up here once dw-register runs on it.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {items.length > 0 && <SshLinksHelp className="text-comp-text-dim" />}
    </div>
  );
}
