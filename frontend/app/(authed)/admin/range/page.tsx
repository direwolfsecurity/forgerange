"use client";

// Range inventory: every device the range is built from and how to reach it.
// Nothing on this page logs in to or changes a device, and there is nowhere
// to type a password. The live column (answering? backed up?) comes from the
// backend's read-only check, /api/range/status.

import { useCallback, useEffect, useMemo, useState } from "react";
import { ManageLink, SshLinksHelp } from "@/components/range/ManageLink";

import { api } from "@/lib/api";
import {
  ASSET_STATUSES,
  ASSET_ZONES,
  type AssetStatus,
  type AssetZone,
  type RangeAsset,
  type RangeStatus,
} from "@/lib/api/rangeAssets";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canOperateRange } from "@/lib/capabilities/infrastructure";

import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Download, Edit2, Plus, Terminal, Trash2, Waypoints, Gauge, Activity, Globe } from "lucide-react";
import Link from "next/link";

import { AssetFormDialog } from "./_components/AssetFormDialog";
import { BackupSyncPanel } from "./_components/BackupSync";
import { EnrollCodes } from "@/components/range/EnrollCodes";
import { LiveCell, LiveSummary } from "./_components/LiveStatus";
import { MarkBuilt } from "./_components/MarkBuilt";
import { KIND_LABEL, STATUS_CLASS, STATUS_LABEL, ZONE_LABEL } from "./_components/labels";

const SELECT_CLASS =
  "h-9 rounded-md border border-input bg-background px-2 text-sm";

// Shown under a device's name when ForgeRange added it itself.
const ADDED_BY_WORDS: Partial<Record<RangeAsset["added_by"], string>> = {
  core_build: "Added by the grey core build",
  proxmox_server: "Added with Admin > Proxmox",
  practice_setup: "Added by practice server setup",
  backup_server: "Added with the backup server",
  self_register: "Registered itself (dw-register)",
};

function matches(a: RangeAsset, needle: string): boolean {
  if (!needle) return true;
  const text = [
    a.name, a.role, a.platform, a.host, a.ssh_alias, a.login_user, a.notes,
    a.mgmt_address, a.seat_network,
    ...a.addresses.map((x) => `${x.address} ${x.label ?? ""} ${x.vlan ?? ""}`),
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return text.includes(needle.toLowerCase());
}

export default function RangeInventoryPage() {
  const { capabilities } = useAppShell();
  const allowed = canOperateRange(capabilities);

  const [assets, setAssets] = useState<RangeAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [zone, setZone] = useState<AssetZone | "">("");
  const [status, setStatus] = useState<AssetStatus | "">("");

  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<RangeAsset | null>(null);

  const load = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    setError(null);
    try {
      setAssets((await api.listRangeAssets()) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load the inventory");
    } finally {
      setLoading(false);
    }
  }, [allowed]);

  useEffect(() => {
    void load();
  }, [load]);

  // Live status loads on its own, so a slow check never holds up the list.
  const [live, setLive] = useState<RangeStatus | null>(null);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);

  const loadLive = useCallback(
    async (refresh = false) => {
      if (!allowed) return;
      setLiveLoading(true);
      setLiveError(null);
      try {
        setLive(await api.getRangeStatus(refresh));
      } catch (err) {
        setLiveError(err instanceof Error ? err.message : "Live status failed");
      } finally {
        setLiveLoading(false);
      }
    },
    [allowed]
  );

  useEffect(() => {
    void loadLive();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void loadLive();
    }, 60_000);
    return () => clearInterval(timer);
  }, [loadLive]);

  const reloadAll = useCallback(() => {
    void load();
    void loadLive();
  }, [load, loadLive]);

  const shown = useMemo(
    () =>
      assets.filter(
        (a) =>
          (!zone || a.zone === zone) &&
          (!status || a.status === status) &&
          matches(a, search.trim())
      ),
    [assets, zone, status, search]
  );

  const byZone = useMemo(() => {
    const groups = new Map<AssetZone, RangeAsset[]>();
    for (const z of ASSET_ZONES) groups.set(z, []);
    for (const a of shown) groups.get(a.zone)?.push(a);
    return groups;
  }, [shown]);

  const seatCounts = useMemo(() => {
    const seats = assets.filter((a) => a.zone === "seat" && a.kind === "firewall");
    return {
      deployed: seats.filter((a) => a.status !== "not_deployed" && a.status !== "retired").length,
      spare: seats.filter((a) => a.status === "not_deployed").length,
    };
  }, [assets]);

  async function exportCsv() {
    setError(null);
    try {
      const text = await api.exportRangeAssetsCsv();
      const blob = new Blob([text ?? ""], { type: "text/csv" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `range-assets-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed");
    }
  }

  async function remove(asset: RangeAsset) {
    if (
      !confirm(
        `Remove "${asset.name}" from the inventory? This only deletes the record. The device itself is not touched.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await api.deleteRangeAsset(asset.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  if (!allowed) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        The range inventory is for platform admins only.
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Range inventory</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            Every device the range is built from and how to reach it: the one
            list. ForgeRange adds what it builds (grey core boxes, Proxmox
            servers, the backup server) by itself; add physical gear with
            Add device. The backup server and Ansible get the list on every
            change. Login usernames only: passwords stay in your password
            manager and are refused here.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" asChild>
            <Link href="/admin/range/map">
              <Waypoints className="w-4 h-4 mr-1" />
              Network map
            </Link>
          </Button>
          <Button variant="outline" asChild>
            <Link href="/admin/range/ansible">
              <Terminal className="w-4 h-4 mr-1" />
              Ansible
            </Link>
          </Button>
          <Button variant="outline" asChild>
            <Link href="/admin/range/checker">
              <Gauge className="w-4 h-4 mr-1" />
              Service checker
            </Link>
          </Button>
          <Button variant="outline" asChild>
            <Link href="/admin/range/grey">
              <Globe className="w-4 h-4 mr-1" />
              Grey control
            </Link>
          </Button>
          <Button variant="outline" asChild>
            <Link href="/admin/range/health">
              <Activity className="w-4 h-4 mr-1" />
              Range health
            </Link>
          </Button>
          <Button variant="outline" onClick={() => void exportCsv()} disabled={!assets.length}>
            <Download className="w-4 h-4 mr-1" />
            Export CSV
          </Button>
          <Button
            onClick={() => {
              setEditing(null);
              setFormOpen(true);
            }}
          >
            <Plus className="w-4 h-4 mr-1" />
            Add device
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm whitespace-pre-wrap">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Input
          className="w-64"
          placeholder="Search name, IP, VLAN, role…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="Filter by area"
          className={SELECT_CLASS}
          value={zone}
          onChange={(e) => setZone(e.target.value as AssetZone | "")}
        >
          <option value="">All areas</option>
          {ASSET_ZONES.map((z) => (
            <option key={z} value={z}>
              {ZONE_LABEL[z]}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by status"
          className={SELECT_CLASS}
          value={status}
          onChange={(e) => setStatus(e.target.value as AssetStatus | "")}
        >
          <option value="">Any status</option>
          {ASSET_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABEL[s]}
            </option>
          ))}
        </select>
        <span className="text-muted-foreground">
          {shown.length} of {assets.length} devices
          {seatCounts.deployed + seatCounts.spare > 0 &&
            ` · seats: ${seatCounts.deployed} deployed, ${seatCounts.spare} not deployed`}
        </span>
      </div>

      {assets.length > 0 && (
        <LiveSummary
          status={live}
          loading={liveLoading}
          error={liveError}
          onRefresh={() => void loadLive(true)}
        />
      )}
      <MarkBuilt assets={assets} live={live} onDone={load} />
      {assets.length > 0 && <BackupSyncPanel refreshKey={assets} />}
      <EnrollCodes canWrite />
      {assets.length > 0 && <SshLinksHelp />}

      {loading && <p className="text-sm text-muted-foreground">Loading the inventory…</p>}

      {!loading && assets.length === 0 && (
        <Panel>
          <PanelBody className="text-sm text-comp-text-dim space-y-2">
            <p>The inventory is empty.</p>
            <p>
              ForgeRange adds what it builds here by itself: add a Proxmox
              server or build the grey core and it shows up. Use{" "}
              <strong>Add device</strong> for physical gear (switches, routers,
              firewalls, Pis).
            </p>
          </PanelBody>
        </Panel>
      )}

      {ASSET_ZONES.map((z) => {
        const rows = byZone.get(z) ?? [];
        if (!rows.length) return null;
        const isSeat = z === "seat";
        return (
          <section key={z} className="space-y-3">
            <SectionHead label={ZONE_LABEL[z]} count={rows.length} />
            <Panel>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs uppercase tracking-wide text-comp-text-dim">
                    <tr className="border-b border-comp-line">
                      <th className="px-3 py-2">Name</th>
                      <th className="px-3 py-2">What</th>
                      <th className="px-3 py-2">Role</th>
                      <th className="px-3 py-2">Management IP</th>
                      <th className="px-3 py-2">{isSeat ? "Seat network" : "Other addresses"}</th>
                      <th className="px-3 py-2">Runs on</th>
                      <th className="px-3 py-2">Login</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Live</th>
                      <th className="px-3 py-2 text-right" aria-label="Actions" />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((a) => (
                      <tr key={a.id} className="border-b border-comp-line last:border-0 align-top">
                        <td className="px-3 py-2 font-medium whitespace-nowrap">
                          {a.name}
                          {ADDED_BY_WORDS[a.added_by] && (
                            <div className="text-xs font-normal text-comp-text-dim">{ADDED_BY_WORDS[a.added_by]}</div>
                          )}
                          {a.ssh_alias && (
                            <div className="font-comp-mono text-xs text-comp-text-dim">
                              ssh {a.ssh_alias}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2 text-comp-text-dim">
                          {KIND_LABEL[a.kind]}
                          {a.platform && <div className="text-xs">{a.platform}</div>}
                        </td>
                        <td className="px-3 py-2 max-w-xs">{a.role || "—"}</td>
                        <td className="px-3 py-2 font-comp-mono whitespace-nowrap">
                          <ManageLink kind={a.kind} address={a.mgmt_address} user={a.login_user} />
                        </td>
                        <td className="px-3 py-2 font-comp-mono text-xs">
                          {isSeat ? (
                            a.seat_network ?? "—"
                          ) : a.addresses.length ? (
                            <ul className="space-y-0.5">
                              {a.addresses.map((x) => (
                                <li key={`${x.address}-${x.vlan ?? ""}`} className="whitespace-nowrap">
                                  {x.address}
                                  {x.vlan != null && (
                                    <span className="text-comp-text-dim"> · vlan {x.vlan}</span>
                                  )}
                                  {x.label && <span className="text-comp-text-dim"> · {x.label}</span>}
                                </li>
                              ))}
                            </ul>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="px-3 py-2 text-comp-text-dim">{a.host ?? "—"}</td>
                        <td className="px-3 py-2 font-comp-mono text-xs">{a.login_user ?? "—"}</td>
                        <td className={`px-3 py-2 whitespace-nowrap ${STATUS_CLASS[a.status]}`}>
                          {STATUS_LABEL[a.status]}
                        </td>
                        <td className="px-3 py-2">
                          <LiveCell
                            live={live?.assets[a.id]}
                            loading={liveLoading}
                            planned={a.status === "planned"}
                          />
                        </td>
                        <td className="px-3 py-2 text-right whitespace-nowrap">
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label={`Edit ${a.name}`}
                            onClick={() => {
                              setEditing(a);
                              setFormOpen(true);
                            }}
                          >
                            <Edit2 className="w-4 h-4" />
                          </Button>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label={`Remove ${a.name}`}
                            onClick={() => void remove(a)}
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </section>
        );
      })}

      <AssetFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        editing={editing}
        onSaved={reloadAll}
      />
    </div>
  );
}
