"use client";

// One table for every kind of Proxmox server, and the backup server. A server
// can be known in two places: the saved login (a node) and the Range Inventory
// (a team's server). toRows puts them together by address, so each shows once.

import { Fragment, useState } from "react";
import Link from "next/link";
import {
  ChevronDown, ChevronRight, ClipboardCheck, Edit2, ExternalLink, Flag, KeyRound, MoreHorizontal, Plug, ShieldOff, Trash2, Wand2,
} from "lucide-react";

import { OpenAsInstructor } from "@/components/range/OpenAsInstructor";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { api } from "@/lib/api";
import type { StaffServer, TeamServer } from "@/lib/api/teamProxmox";
import { TAB_OF, roleOf, type ServerTab } from "@/lib/proxmox/roles";
import type { ProxmoxNode } from "@/lib/types";
import { FlagHelperDialog } from "./FlagHelperDialog";
import { HostAndNetwork } from "./HostAndNetwork";
import { OneLoginDialog } from "./OneLoginDialog";
import { PermissionsCheckDialog } from "./PermissionsCheckDialog";

export interface ServerRow {
  key: string;
  tab: ServerTab;
  name: string;
  address: string | null;
  node?: ProxmoxNode;
  team?: TeamServer;
  staff?: StaffServer;
}

const plain = (address: string) => address.split("/")[0];

export function toRows(nodes: ProxmoxNode[], teams: TeamServer[], staff: StaffServer[]): ServerRow[] {
  const used = new Set<string>();
  const rows: ServerRow[] = teams.map((t) => {
    const node = nodes.find((n) => t.address !== null && plain(n.ip_address) === t.address);
    if (node) used.add(node.id);
    return { key: t.asset_id, tab: node ? TAB_OF[roleOf(node)] : "blue", name: t.name, address: t.address, node, team: t };
  });
  for (const n of nodes) {
    if (used.has(n.id)) continue;
    rows.push({
      key: n.id,
      tab: TAB_OF[roleOf(n)],
      name: n.name ?? n.ip_address,
      address: plain(n.ip_address),
      node: n,
      staff: staff.find((s) => s.id === n.id),
    });
  }
  const backup = staff.find((s) => s.role === "backup");
  if (backup) rows.push({ key: "backup", tab: "white", name: backup.name, address: backup.address, staff: backup });
  return rows.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
}

const NEXT: Record<TeamServer["next"], string> = {
  set_up: "Not locked down yet",
  lock_again: "One login changed: lock down again",
  back_up: "Not backed up yet: lock down again",
  team: "Locked down, no team",
  one_login: "Locked down, One login off",
  ready: "Ready",
};

const HELPER: Record<TeamServer["flag_helper"], string> = {
  none: "",
  silent: "Flag helper isn't answering",
  old: "Flag helper needs an update",
  ok: "Flag helper on",
};

const STATUS: Record<string, string> = {
  online: "Online",
  unreachable: "Not reachable",
  auth_failed: "Saved login refused",
  tls_mismatch: "Certificate changed",
  decrypt_failed: "Saved login can't be read",
  error: "Error",
};

// The health service checks every minute. An older status may no longer be true.
const STALE_AFTER_MS = 5 * 60 * 1000;
const isStale = (n: ProxmoxNode) => !n.last_checked || Date.now() - new Date(n.last_checked).getTime() > STALE_AFTER_MS;

const isDown = (n: ProxmoxNode) => !!n.status && n.status in STATUS && n.status !== "online";

/** Something on this server waits for the admin. */
export const needsYou = (r: ServerRow) => (!!r.team && r.team.next !== "ready") || (!!r.node && isDown(r.node));

function Status({ node }: { node: ProxmoxNode }) {
  const checked = node.last_checked ? new Date(node.last_checked).toLocaleString() : "never";
  return (
    <span title={`Last checked: ${checked}`} className={isDown(node) ? "text-destructive" : ""}>
      {STATUS[node.status ?? ""] ?? "Not checked yet"}
      {isStale(node) && <span className="text-muted-foreground"> (last checked {checked})</span>}
    </span>
  );
}

const oneLoginOn = (r: ServerRow) => r.team?.one_login ?? r.staff?.one_login ?? false;
const assetOf = (r: ServerRow) => r.team?.asset_id ?? r.staff?.asset_id ?? null;
const kindOf = (r: ServerRow) => (r.team ? "team" : r.key === "backup" ? "backup" : "staff");

const USE_HEAD: Record<ServerTab, string> = { blue: "Team", practice: "Runs", grey: "", red: "Team", white: "" };

export function ServersTable({
  tab,
  rows,
  testing,
  onChanged,
  onSetUp,
  onTest,
  onForget,
  onRemove,
  onEdit,
  onPracticeSetup,
}: {
  tab: ServerTab;
  rows: ServerRow[];
  /** The node whose connection is being tested. */
  testing: string | null;
  onChanged: () => void;
  onSetUp: (server: TeamServer) => void;
  onTest: (node: ProxmoxNode) => void;
  onForget: (node: ProxmoxNode) => void;
  onRemove: (node: ProxmoxNode) => void;
  onEdit: (node: ProxmoxNode) => void;
  onPracticeSetup: (node: ProxmoxNode) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [opening, setOpening] = useState<ServerRow | null>(null);
  const [signin, setSignin] = useState<ServerRow | null>(null);
  const [flagHelper, setFlagHelper] = useState<TeamServer | null>(null);
  const [checking, setChecking] = useState<TeamServer | null>(null);
  const useHead = USE_HEAD[tab];

  function use(r: ServerRow) {
    if (tab === "practice" && r.node) return `${r.node.practice_max_labs} labs at once`;
    return r.team?.team_name ?? "No team";
  }

  function nextStep(r: ServerRow) {
    const team = r.team;
    if (team?.next === "set_up") return <Button size="sm" disabled={!r.address} onClick={() => onSetUp(team)}>Set up…</Button>;
    if (team?.next === "team") return <Button size="sm" asChild><Link href="/admin/teams">Give it to a team</Link></Button>;
    if (team?.next === "lock_again" || team?.next === "back_up") {
      return <Button size="sm" disabled={!r.address} onClick={() => setChecking(team)}>Check permissions</Button>;
    }
    if (!oneLoginOn(r) && (team || r.staff)) {
      return (
        <Button size="sm" variant={team ? "default" : "outline"} disabled={!r.address} onClick={() => setSignin(r)}>
          Turn on One login…
        </Button>
      );
    }
    return null;
  }

  return (
    <div className="rounded-md border overflow-x-auto">
      {/* On a phone each server is a block of its own, not a row. */}
      <table className="w-full text-sm max-sm:block">
        <thead className="bg-muted/40 max-sm:hidden">
          <tr>
            <th className="px-3 py-2 text-left">Server</th>
            {useHead && <th className="px-3 py-2 text-left">{useHead}</th>}
            <th className="px-3 py-2 text-left">State</th>
            <th className="px-3 py-2"><span className="sr-only">Actions</span></th>
          </tr>
        </thead>
        <tbody className="max-sm:block">
          {rows.map((r) => {
            const { node, team } = r;
            const isOpen = open === r.key;
            const Chevron = isOpen ? ChevronDown : ChevronRight;
            return (
              <Fragment key={r.key}>
                <tr className="border-t max-sm:block max-sm:py-2">
                  <td className="px-3 py-2 whitespace-nowrap max-sm:block max-sm:py-1">
                    <div className="flex items-start gap-2">
                      {node ? (
                        <button
                          type="button"
                          className="mt-0.5"
                          aria-expanded={isOpen}
                          aria-label={`Processor, memory and disks of ${r.name}`}
                          onClick={() => setOpen(isOpen ? null : r.key)}
                        >
                          <Chevron className="w-4 h-4" />
                        </button>
                      ) : (
                        <span className="w-4" />
                      )}
                      <div>
                        {r.name}
                        <div className="text-xs text-muted-foreground">{r.address ?? "No address in the inventory"}</div>
                      </div>
                    </div>
                  </td>
                  {useHead && <td className="px-3 py-2 max-sm:block max-sm:py-0 max-sm:pl-9">{use(r)}</td>}
                  <td className="px-3 py-2 max-sm:block max-sm:py-1 max-sm:pl-9">
                    {team && <div>{NEXT[team.next]}</div>}
                    <div className={team ? "text-xs" : ""}>
                      {node ? <Status node={node} /> : team && <span className="text-muted-foreground">No saved login</span>}
                    </div>
                    {team && HELPER[team.flag_helper] && (
                      <div className={team.flag_helper === "ok" ? "text-xs" : "text-xs text-amber-500"}>
                        {HELPER[team.flag_helper]}
                      </div>
                    )}
                    {node && !node.tls_fingerprint && (
                      <div className="text-xs text-amber-500">Certificate not checked: use Test connection</div>
                    )}
                    {r.key === "backup" && <div>One login {oneLoginOn(r) ? "on" : "off"}</div>}
                  </td>
                  <td className="px-3 py-2 max-sm:block max-sm:py-1 max-sm:pl-9">
                    <div className="flex items-center justify-end gap-2 whitespace-nowrap max-sm:flex-wrap max-sm:justify-start">
                      {nextStep(r)}
                      {oneLoginOn(r) && assetOf(r) && (
                        <Button size="sm" variant="outline" onClick={() => setOpening(r)}>
                          <ExternalLink className="w-4 h-4 mr-1" />
                          Open as instructor
                        </Button>
                      )}
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <Button size="icon" variant="ghost" aria-label={`More for ${r.name}`}>
                            <MoreHorizontal className="w-4 h-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          {team && (
                            <DropdownMenuItem disabled={!r.address} onSelect={() => setChecking(team)}>
                              <ClipboardCheck /> Check permissions, lock down
                            </DropdownMenuItem>
                          )}
                          {(team || r.staff) && (
                            <DropdownMenuItem disabled={!r.address} onSelect={() => setSignin(r)}>
                              <KeyRound /> One login…
                            </DropdownMenuItem>
                          )}
                          {team && (
                            <DropdownMenuItem disabled={!r.address} onSelect={() => setFlagHelper(team)}>
                              <Flag /> {team.flag_helper === "none" ? "Install the flag helper…" : "Install the flag helper again…"}
                            </DropdownMenuItem>
                          )}
                          {node?.practice_labs && (
                            <DropdownMenuItem onSelect={() => onPracticeSetup(node)}>
                              <Wand2 /> Run setup again
                            </DropdownMenuItem>
                          )}
                          {node && (
                            <>
                              <DropdownMenuItem disabled={testing === node.id} onSelect={() => onTest(node)}>
                                <Plug /> Test connection
                              </DropdownMenuItem>
                              <DropdownMenuSeparator />
                              <DropdownMenuItem onSelect={() => onEdit(node)}>
                                <Edit2 /> Edit
                              </DropdownMenuItem>
                              {node.tls_fingerprint && (
                                <DropdownMenuItem onSelect={() => onForget(node)}>
                                  <ShieldOff /> Stop checking the certificate
                                </DropdownMenuItem>
                              )}
                              <DropdownMenuItem variant="destructive" onSelect={() => onRemove(node)}>
                                <Trash2 /> {team ? "Remove the saved login" : "Remove from ForgeRange"}
                              </DropdownMenuItem>
                            </>
                          )}
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </td>
                </tr>
                {isOpen && node && (
                  <tr className="max-sm:block">
                    <td colSpan={useHead ? 4 : 3} className="px-3 pb-4 pt-1 max-sm:block">
                      <HostAndNetwork node={node} />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
          {rows.length === 0 && (
            <tr>
              <td colSpan={useHead ? 4 : 3} className="px-3 py-4 text-center text-muted-foreground">
                {tab === "white" ? "No backup server yet. Connect one below." : "None yet. Add server, at the top, adds one."}
              </td>
            </tr>
          )}
        </tbody>
      </table>
      {checking && (
        <PermissionsCheckDialog
          server={checking}
          onClose={() => {
            setChecking(null);
            onChanged();
          }}
        />
      )}
      {flagHelper && (
        <FlagHelperDialog
          server={flagHelper}
          onClose={(changed) => {
            setFlagHelper(null);
            if (changed) onChanged();
          }}
        />
      )}
      {opening && (
        <OpenAsInstructor
          assetId={assetOf(opening) ?? ""}
          name={opening.name}
          kind={kindOf(opening)}
          onClose={() => setOpening(null)}
        />
      )}
      {signin && (
        <OneLoginDialog
          server={{ name: signin.name, address: signin.address, port: signin.staff?.port, one_login: oneLoginOn(signin) }}
          kind={kindOf(signin)}
          turn={
            signin.team
              ? {
                  on: (body) => api.turnOnOneLogin(signin.team!.asset_id, body),
                  off: (body) => api.turnOffOneLogin(signin.team!.asset_id, body),
                }
              : {
                  on: (body) => api.turnOnStaffLogin(signin.staff!.id, body),
                  off: (body) => api.turnOffStaffLogin(signin.staff!.id, body),
                }
          }
          onClose={(changed) => {
            setSignin(null);
            if (changed) onChanged();
          }}
        />
      )}
    </div>
  );
}
