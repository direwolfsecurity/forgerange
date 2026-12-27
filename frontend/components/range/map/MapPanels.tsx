"use client";

// The three pop-ups of the network map:
//   HoverCard    - a quick look while the mouse is over a node
//   DetailsPanel - everything about the clicked node, on the right
//   TeamMenu     - right-click: the team this gear belongs to
// Team members are shown by login name (their alias) only.

import Link from "next/link";
import { X } from "lucide-react";

import type {
  AssetLive,
  MapLink,
  MapNode,
  MapTeam,
  RangeMap,
} from "@/lib/api/rangeAssets";
import { ManageLink } from "@/components/range/ManageLink";

import type { Reach } from "./NetworkMapCanvas";
import { hexPath } from "./layout";

const KIND_TEXT: Record<string, string> = {
  switch: "Switch",
  router: "Router",
  firewall: "Firewall",
  hypervisor: "Proxmox / hypervisor",
  vm: "VM",
  container: "Container",
  pi: "Raspberry Pi",
  appliance: "Appliance",
  other: "Device",
};

const STATUS_TEXT: Record<string, string> = {
  planned: "Planned",
  building: "Being built",
  built: "Built",
  verified: "Verified",
  not_deployed: "Not deployed",
  retired: "Retired",
};

const BACKUP_TEXT: Record<string, string> = {
  success: "Backed up",
  no_connection: "Backup can't log in",
  fail: "Backup failed",
  never: "Not backed up yet",
  not_in_oxidized: "Not on the backup server",
};

function ReachText({ reach, live }: { reach: Reach; live?: AssetLive }) {
  switch (reach) {
    case "up":
      return (
        <span className="text-comp-telemetry">
          ● Answering{live?.how ? ` (${live.how}${live.ms != null ? `, ${Math.round(live.ms)} ms` : ""})` : ""}
        </span>
      );
    case "degraded":
      return <span className="text-comp-signal">● Partly up</span>;
    case "down":
      return <span className="text-destructive">● Not answering</span>;
    case "planned_down":
      return <span className="text-comp-text-faint">Not answering yet (planned)</span>;
    case "not_checked":
      return (
        <span className="text-comp-text-faint">
          {live?.how === "service checker" ? "Not checked yet (behind the team's firewall)" : "Not checked (not deployed)"}
        </span>
      );
    case "no_address":
      return <span className="text-comp-text-faint">No address to check</span>;
    default:
      return <span className="text-comp-text-faint">Checking…</span>;
  }
}

function TeamHex({ colour, size = 12 }: { colour?: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="-6 -6 12 12" aria-hidden className="shrink-0">
      <path d={hexPath(5.5)} fill={colour ?? "var(--comp-text-dim)"} />
    </svg>
  );
}

function addressesOn(node: MapNode, links: MapLink[], byId: Map<string, MapNode>) {
  return links
    .filter((l) => l.device === node.id)
    .map((l) => {
      const net = byId.get(l.network);
      return {
        key: l.network,
        address: l.address,
        net: net?.type === "network" ? (net.inside_of ? "inside" : net.name) : l.network,
        vlan: net?.type === "network" ? net.vlan : null,
        mgmt: l.kind === "mgmt",
        role: l.role,
        netId: l.network,
      };
    });
}

function networkCounts(id: string, links: MapLink[], statusOf: (id: string) => Reach) {
  const devices = [...new Set(links.filter((l) => l.network === id).map((l) => l.device))];
  const up = devices.filter((d) => statusOf(d) === "up").length;
  const down = devices.filter((d) => statusOf(d) === "down").length;
  return { devices, up, down };
}

// ---------------------------------------------------------------- hover

export function HoverCard({
  node,
  x,
  y,
  width,
  live,
  reach,
  links,
  byId,
  team,
  blockedBy,
  statusOf,
}: {
  node: MapNode;
  x: number;
  y: number;
  width: number;
  live?: AssetLive;
  reach: Reach;
  links: MapLink[];
  byId: Map<string, MapNode>;
  team?: MapTeam;
  blockedBy?: string;
  statusOf: (id: string) => Reach;
}) {
  const left = x + 280 > width ? x - 276 : x + 16;
  const style = { left, top: y + 14 };
  const box =
    "pointer-events-none absolute z-20 w-64 rounded-md border border-comp-line-strong bg-comp-panel px-3 py-2 text-xs shadow-lg";

  if (node.type === "network") {
    const c = networkCounts(node.id, links, statusOf);
    return (
      <div className={box} style={style}>
        <div className="font-mono text-sm text-comp-text">{node.inside_of ? node.name : node.cidr}</div>
        <div className="text-comp-text-dim">
          {[node.vlan ? `VLAN ${node.vlan}` : null, node.label, node.mgmt ? "management network" : null]
            .filter(Boolean)
            .join(" · ") || "Network"}
        </div>
        <div className="mt-1">
          {c.devices.length} device{c.devices.length === 1 ? "" : "s"}
          {c.up > 0 && <span className="text-comp-telemetry">, {c.up} answering</span>}
          {c.down > 0 && <span className="text-destructive">, {c.down} not answering</span>}
        </div>
        {c.devices.length === 0 && <div className="text-comp-text-faint">Nothing on it in the inventory yet</div>}
      </div>
    );
  }

  const addrs = addressesOn(node, links, byId).filter((a) => a.address);
  return (
    <div className={box} style={style}>
      <div className="flex items-center gap-2">
        <span className="text-sm font-semibold text-comp-text">{node.name}</span>
        <span className="text-comp-text-dim">{KIND_TEXT[node.kind] ?? node.kind}</span>
      </div>
      {node.role && <div className="text-comp-text-dim">{node.role}</div>}
      <div className="mt-1">
        <ReachText reach={reach} live={live} />
      </div>
      {blockedBy && <div className="text-comp-signal">Behind {blockedBy}, which isn&apos;t answering</div>}
      {live?.backup && (
        <div className={live.backup.status === "success" && !live.backup.late ? "text-comp-text-dim" : "text-comp-signal"}>
          {BACKUP_TEXT[live.backup.status] ?? live.backup.status}
          {live.backup.late && " (late)"}
        </div>
      )}
      <div className="mt-1 space-y-0.5 font-mono text-[11px] text-comp-text-dim">
        {node.mgmt_address && <div>manage {node.mgmt_address}</div>}
        {addrs
          .filter((a) => a.address !== node.mgmt_address)
          .slice(0, 6)
          .map((a) => (
            <div key={a.key}>
              {a.address} <span className="text-comp-text-faint">{a.net}</span>
            </div>
          ))}
      </div>
      {team && (
        <div className="mt-1 flex items-center gap-1 text-comp-text">
          {team.name} <span className="text-comp-text-faint">· right-click for the team</span>
        </div>
      )}
      <div className="mt-1 text-comp-text-faint">{STATUS_TEXT[node.status] ?? node.status} · click for details</div>
    </div>
  );
}

// ---------------------------------------------------------------- details

export function DetailsPanel({
  node,
  live,
  reach,
  links,
  byId,
  team,
  teamColour,
  childrenOf,
  statusOf,
  folded,
  onToggle,
  onSelect,
  onClose,
}: {
  node: MapNode;
  live?: AssetLive;
  reach: Reach;
  links: MapLink[];
  byId: Map<string, MapNode>;
  team?: MapTeam;
  teamColour?: string;
  childrenOf: Map<string, string[]>;
  statusOf: (id: string) => Reach;
  folded: boolean;
  onToggle: () => void;
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const parent = node.parent ? byId.get(node.parent) : undefined;
  const kids = childrenOf.get(node.id) ?? [];
  const row = "flex justify-between gap-3";
  const label = "text-comp-text-faint";

  return (
    <aside className="flex w-80 shrink-0 flex-col gap-3 overflow-y-auto rounded-md border border-comp-line bg-comp-panel p-3 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="font-semibold text-comp-text">
            {node.type === "network" ? (node.inside_of ? node.name : node.cidr) : node.name}
          </div>
          <div className="text-xs text-comp-text-dim">
            {node.type === "network"
              ? [node.vlan ? `VLAN ${node.vlan}` : null, node.label, node.mgmt ? "management network" : "network"]
                  .filter(Boolean)
                  .join(" · ")
              : `${KIND_TEXT[node.kind] ?? node.kind}${node.platform ? ` · ${node.platform}` : ""}`}
          </div>
        </div>
        <button onClick={onClose} className="text-comp-text-dim hover:text-comp-text" aria-label="Close details">
          <X className="h-4 w-4" />
        </button>
      </div>

      {node.type === "device" ? (
        <>
          {node.role && <p className="text-comp-text-dim">{node.role}</p>}
          <div className="space-y-1">
            <div className={row}>
              <span className={label}>Live</span>
              <ReachText reach={reach} live={live} />
            </div>
            {live?.backup && (
              <div className={row}>
                <span className={label}>Config backup</span>
                <span>
                  {BACKUP_TEXT[live.backup.status] ?? live.backup.status}
                  {live.backup.late && " (late)"}
                  {live.backup.last_end && live.backup.status === "success" && (
                    <span className="text-comp-text-faint"> {new Date(live.backup.last_end).toLocaleString()}</span>
                  )}
                </span>
              </div>
            )}
            <div className={row}>
              <span className={label}>Inventory status</span>
              <span>{STATUS_TEXT[node.status] ?? node.status}</span>
            </div>
            {node.host && (
              <div className={row}>
                <span className={label}>Runs on</span>
                <span>{node.host}</span>
              </div>
            )}
            {node.login_user && (
              <div className={row}>
                <span className={label}>Login user</span>
                <span className="font-mono">{node.login_user}</span>
              </div>
            )}
            <div className={row}>
              <span className={label}>Manage it at</span>
              <ManageLink kind={node.kind} address={node.mgmt_address} user={node.login_user} />
            </div>
          </div>

          <div>
            <div className="mb-1 text-xs uppercase tracking-wide text-comp-text-faint">Networks</div>
            <ul className="space-y-1">
              {addressesOn(node, links, byId).map((a) => (
                <li key={a.key} className="flex justify-between gap-2 font-mono text-xs">
                  <button className="text-left hover:underline" onClick={() => onSelect(a.netId)}>
                    {a.net}
                    {a.vlan ? <span className="text-comp-text-faint"> vlan {a.vlan}</span> : null}
                  </button>
                  <span className={a.mgmt ? "text-comp-telemetry" : "text-comp-text-dim"}>
                    {a.address ?? a.role ?? ""}
                    {a.mgmt ? " mgmt" : ""}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <div className="mb-1 text-xs uppercase tracking-wide text-comp-text-faint">Team</div>
            {team ? (
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <TeamHex colour={teamColour} size={14} />
                  <span className="font-semibold">{team.name}</span>
                </div>
                <div className="text-xs text-comp-text-dim">
                  {team.members.length ? team.members.join(", ") : "No players on this team yet"}
                </div>
              </div>
            ) : (
              <div className="text-xs text-comp-text-faint">
                Not on a team. <Link className="underline" href="/admin/teams">Give it to a team</Link>
              </div>
            )}
          </div>
        </>
      ) : (
        <>
          <NetworkMembers node={node} links={links} byId={byId} statusOf={statusOf} onSelect={onSelect} />
          {kids.length > 0 && (
            <button className="self-start rounded-md border border-comp-line px-2 py-1 text-xs hover:bg-comp-panel-alt" onClick={onToggle}>
              {folded ? "Open this network on the map" : "Fold this network up on the map"}
            </button>
          )}
        </>
      )}

      {parent && (
        <div className="text-xs text-comp-text-faint">
          Reached through{" "}
          <button className="underline" onClick={() => onSelect(parent.id)}>
            {parent.type === "network" ? (parent.inside_of ? parent.name : parent.cidr) : parent.name}
          </button>
        </div>
      )}
      <Link href="/admin/range" className="text-xs text-comp-text-dim underline">
        Change it in the Range Inventory
      </Link>
    </aside>
  );
}

function NetworkMembers({
  node,
  links,
  byId,
  statusOf,
  onSelect,
}: {
  node: MapNode;
  links: MapLink[];
  byId: Map<string, MapNode>;
  statusOf: (id: string) => Reach;
  onSelect: (id: string) => void;
}) {
  const here = links.filter((l) => l.network === node.id);
  if (!here.length) return <p className="text-xs text-comp-text-faint">Nothing on this network in the inventory yet.</p>;
  return (
    <div>
      <div className="mb-1 text-xs uppercase tracking-wide text-comp-text-faint">On this network</div>
      <ul className="space-y-1">
        {here.map((l) => {
          const d = byId.get(l.device);
          const r = statusOf(l.device);
          return (
            <li key={l.device} className="flex justify-between gap-2 text-xs">
              <button className="text-left hover:underline" onClick={() => onSelect(l.device)}>
                <span className={r === "up" ? "text-comp-telemetry" : r === "degraded" ? "text-comp-signal" : r === "down" ? "text-destructive" : "text-comp-text-faint"}>●</span>{" "}
                {d?.name ?? l.device}
              </button>
              <span className="font-mono text-comp-text-dim">
                {l.address ?? l.role ?? ""}
                {l.kind === "mgmt" ? " mgmt" : ""}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- right-click

/** The team for a node: a device's own team, or for a network the first
 * team found on it or anywhere below it. */
function teamFor(node: MapNode, map: RangeMap, byId: Map<string, MapNode>, childrenOf: Map<string, string[]>): MapTeam | undefined {
  const teams = new Map(map.teams.map((t) => [t.id, t]));
  const stack = [node.id];
  while (stack.length) {
    const id = stack.shift()!;
    const n = byId.get(id);
    if (n?.type === "device" && n.team_id) return teams.get(n.team_id);
    stack.push(...(childrenOf.get(id) ?? []));
  }
  return undefined;
}

export function TeamMenu({
  node,
  x,
  y,
  width,
  height,
  map,
  byId,
  childrenOf,
  colours,
  focused,
  statusOf,
  onFocus,
  onSelect,
  onClose,
}: {
  node: MapNode;
  x: number;
  y: number;
  width: number;
  height: number;
  map: RangeMap;
  byId: Map<string, MapNode>;
  childrenOf: Map<string, string[]>;
  colours: Map<string, string>;
  focused: string | null;
  statusOf: (id: string) => Reach;
  onFocus: (id: string | null) => void;
  onSelect: (id: string) => void;
  onClose: () => void;
}) {
  const team = teamFor(node, map, byId, childrenOf);
  const left = Math.min(x, width - 270);
  const top = Math.min(y, height - 300);
  return (
    <div
      className="absolute z-30 w-64 rounded-md border border-comp-line-strong bg-comp-panel p-3 text-sm shadow-xl"
      style={{ left: Math.max(4, left), top: Math.max(4, top) }}
      onClick={(e) => e.stopPropagation()}
      onPointerDown={(e) => e.stopPropagation()}
    >
      <div className="mb-2 flex items-center justify-between text-xs text-comp-text-faint">
        <span>{node.type === "network" ? (node.inside_of ? node.name : node.cidr) : node.name}</span>
        <button onClick={onClose} aria-label="Close" className="hover:text-comp-text">
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
      {team ? (
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            <TeamHex colour={colours.get(team.id)} size={16} />
            <span className="font-semibold">{team.name}</span>
          </div>
          <div>
            <div className="text-xs text-comp-text-faint">Players</div>
            <div className="text-xs">{team.members.length ? team.members.join(", ") : "None yet"}</div>
          </div>
          <div>
            <div className="text-xs text-comp-text-faint">Gear</div>
            <ul className="space-y-0.5">
              {team.devices.map((id) => {
                const d = byId.get(id);
                const r = statusOf(id);
                return (
                  <li key={id}>
                    <button className="text-xs hover:underline" onClick={() => onSelect(id)}>
                      <span className={r === "up" ? "text-comp-telemetry" : r === "degraded" ? "text-comp-signal" : r === "down" ? "text-destructive" : "text-comp-text-faint"}>●</span>{" "}
                      {d?.name ?? id}
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
          <div className="flex gap-2 pt-1">
            {focused === team.id ? (
              <button className="rounded-md border border-comp-line px-2 py-1 text-xs hover:bg-comp-panel-alt" onClick={() => onFocus(null)}>
                Show every team
              </button>
            ) : (
              <button className="rounded-md border border-comp-line px-2 py-1 text-xs hover:bg-comp-panel-alt" onClick={() => onFocus(team.id)}>
                Show only this team
              </button>
            )}
            <Link href="/admin/teams" className="rounded-md border border-comp-line px-2 py-1 text-xs hover:bg-comp-panel-alt">
              Teams page
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-2 text-xs">
          <p className="text-comp-text-dim">
            {node.type === "network" ? "No team has gear on this network." : "This device is not on a team."}
          </p>
          <Link href="/admin/teams" className="underline">
            Give gear to a team
          </Link>
        </div>
      )}
    </div>
  );
}
