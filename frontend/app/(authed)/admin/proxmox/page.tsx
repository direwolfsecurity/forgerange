"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import type { ProxmoxNode } from "@/lib/types";
import type { TeamServer } from "@/lib/api/teamProxmox";
import { ROLE_LABEL, ROLE_ORDER, type NodeRole } from "@/lib/proxmox/roles";

import { Button } from "@/components/ui/button";
import { Plus, Edit2, Trash2, Plug, ShieldCheck, ShieldOff, Wand2 } from "lucide-react";
import type { BackupServerInfo } from "@/lib/api/practiceServers";
import { PracticeSetupDialog } from "./_components/PracticeSetupDialog";
import { BackupServerPanel } from "./_components/BackupServerPanel";
import { LabTemplatesPanel } from "./_components/LabTemplatesPanel";
import { StaffServersPanel } from "./_components/StaffServersPanel";
import { TeamServersPanel } from "./_components/TeamServersPanel";
import { GreyCoreBuildPanel } from "./_components/GreyCoreBuildPanel";
import { AddServerDialog } from "./_components/AddServerDialog";
import { NodeFormDialog } from "./_components/NodeFormDialog";
import { HostAndNetwork } from "./_components/HostAndNetwork";

function fmt(ts?: string | null) {
  return ts ? new Date(ts).toLocaleString() : "never";
}

// The health loop checks every minute. A status older than this was not
// refreshed by it, so it may no longer be true.
const STALE_AFTER_MS = 5 * 60 * 1000;
const isStale = (ts?: string | null) =>
  !ts || Date.now() - new Date(ts).getTime() > STALE_AFTER_MS;

export default function ProxmoxNodesPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [nodes, setNodes] = useState<ProxmoxNode[]>([]);
  const [loading, setLoading] = useState(true);
  // After the first load, refreshes happen in the background: replacing the
  // page with "Loading" would close (and reset) any open dialog.
  const [loadedOnce, setLoadedOnce] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [testing, setTesting] = useState<string | null>(null);
  // A node whose certificate the admin has been shown but not yet pinned.
  const [toTrust, setToTrust] = useState<{
    node: ProxmoxNode;
    fingerprint: string;
  } | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [startRole, setStartRole] = useState<NodeRole | null>(null);
  // Add server: open for a new one ("new") or for a team server that was only added so far.
  const [adding, setAdding] = useState<"new" | TeamServer | null>(null);
  const [teamRefresh, setTeamRefresh] = useState(0);
  const [setupOpen, setSetupOpen] = useState(false);
  // Set: run setup again on this server; null: set up a new one.
  const [setupServer, setSetupServer] = useState<ProxmoxNode | null>(null);
  const [backup, setBackup] = useState<BackupServerInfo | null>(null);
  const [editing, setEditing] = useState<ProxmoxNode | null>(null);

  const load = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      setNodes((await api.listProxmoxNodes()) ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load nodes");
    } finally {
      setLoading(false);
      setLoadedOnce(true);
    }
  }, [allowed]);

  useEffect(() => {
    void load();
  }, [load]);

  async function test(node: ProxmoxNode) {
    setTesting(node.id);
    setError(null);
    setNotice(null);
    setToTrust(null);
    try {
      const res = await api.testProxmoxNode(node.id);
      setNotice(`${node.name ?? node.ip_address}: connection OK.`);
      // Reachable but not pinned: show what it presents so it can be checked
      // against the Proxmox UI and pinned.
      if (!res.pinned && res.observed_fingerprint) {
        setToTrust({ node, fingerprint: res.observed_fingerprint });
      }
    } catch (err) {
      setError(
        `${node.name ?? node.ip_address}: ${
          err instanceof Error ? err.message : "test failed"
        }`
      );
    } finally {
      setTesting(null);
      await load(); // the backend records status and last_checked either way
    }
  }

  async function trust() {
    if (!toTrust) return;
    setError(null);
    setNotice(null);
    try {
      await api.trustProxmoxCertificate(toTrust.node.id, toTrust.fingerprint);
      setNotice(
        `${toTrust.node.name ?? toTrust.node.ip_address}: certificate pinned. Connections now fail if it changes.`
      );
      setToTrust(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not pin the certificate");
    }
  }

  async function forget(node: ProxmoxNode) {
    if (
      !confirm(
        `Stop verifying the certificate for "${node.name ?? node.ip_address}"? Connections to it will no longer be checked.`
      )
    ) {
      return;
    }
    setError(null);
    setNotice(null);
    try {
      await api.forgetProxmoxCertificate(node.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the pin");
    }
  }

  async function remove(node: ProxmoxNode) {
    if (
      !confirm(
        `Delete node "${node.name ?? node.ip_address}"? This only removes the record here, not anything on the server.`
      )
    ) {
      return;
    }
    setError(null);
    setNotice(null);
    try {
      await api.deleteProxmoxNode(node.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  if (!allowed) {
    return (
      <div className="p-6 text-sm text-muted-foreground">
        Only the platform administrator can manage Proxmox nodes.
      </div>
    );
  }

  if (loading && !loadedOnce) {
    return <div className="p-6 text-sm text-muted-foreground">Loading nodes…</div>;
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Proxmox nodes</h1>
          <p className="text-sm text-muted-foreground">
            Platform infrastructure shared by every organization. Session
            capacity is the number of sessions a node runs at once.
          </p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setAdding("new")}>
            <Plus className="w-4 h-4 mr-1" />
            Add server
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-md border px-3 py-2 text-sm">{notice}</div>
      )}
      {toTrust && (
        <div className="rounded-md border px-3 py-3 text-sm space-y-2">
          <div>
            This node&apos;s certificate is not verified yet. It presents
            SHA-256 fingerprint:
          </div>
          <code className="block break-all text-xs">{toTrust.fingerprint}</code>
          <div className="text-muted-foreground">
            Compare it with the one in Proxmox (Datacenter, then the node,
            System, Certificates) before pinning. Pinning makes every
            connection, including the console, fail if the certificate changes.
          </div>
          <div className="flex gap-2">
            <Button size="sm" onClick={() => void trust()}>
              Pin this certificate
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setToTrust(null)}>
              Not now
            </Button>
          </div>
        </div>
      )}

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Name</th>
              <th className="px-3 py-2 text-left">Address</th>
              <th className="px-3 py-2 text-left">User</th>
              <th className="px-3 py-2 text-left">Status</th>
              <th className="px-3 py-2 text-left">Certificate</th>
              <th className="px-3 py-2 text-left">Last checked</th>
              <th className="px-3 py-2 text-right">Capacity</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {ROLE_ORDER.map((role) => {
              const group = nodes.filter((n) => (n.role ?? (n.practice_labs ? "practice" : "infrastructure")) === role);
              if (group.length === 0) return null;
              return (
                <Fragment key={role}>
                  <tr className="border-t bg-muted/20">
                    <td colSpan={8} className="px-3 py-1.5 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      {ROLE_LABEL[role]} <span className="font-normal">({group.length})</span>
                    </td>
                  </tr>
                  {group.map((n) => (
              <tr key={n.id} className="border-t">
                <td className="px-3 py-2">{n.name ?? "—"}</td>
                <td className="px-3 py-2 text-muted-foreground">
                  <div>{n.ip_address}</div>
                  <div className="text-xs">{n.api_url}</div>
                </td>
                <td className="px-3 py-2 text-muted-foreground">{n.username}</td>
                <td className="px-3 py-2">
                  {n.status ?? "unknown"}
                  {isStale(n.last_checked) && (
                    <span
                      className="ml-1 text-xs text-muted-foreground"
                      title="Not checked in the last 5 minutes. Click Test connection, or check that the node health service is running."
                    >
                      (stale)
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-muted-foreground">
                  {n.tls_fingerprint ? (
                    <span title={n.tls_fingerprint} className="inline-flex items-center gap-1">
                      <ShieldCheck className="w-4 h-4" /> pinned
                    </span>
                  ) : (
                    <span
                      title="Connections to this node are not verified. Test the connection to pin it."
                      className="inline-flex items-center gap-1"
                    >
                      <ShieldOff className="w-4 h-4" /> not verified
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-muted-foreground">
                  {fmt(n.last_checked)}
                </td>
                <td className="px-3 py-2 text-right">
                  {n.practice_labs ? (
                    <span title={`Practice labs: vmbr${n.practice_bridge_first} +${n.practice_bridge_count - 1}, pool ${n.practice_pool}`}>
                      {n.practice_max_labs} labs
                    </span>
                  ) : (
                    n.max_concurrent_sessions
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  <div className="flex justify-end gap-2">
                    {n.practice_labs && (
                      <Button
                        size="icon"
                        variant="ghost"
                        title="Run setup again (bridges, login, backup server, templates)"
                        onClick={() => {
                          setSetupServer(n);
                          setSetupOpen(true);
                        }}
                      >
                        <Wand2 className="w-4 h-4" />
                      </Button>
                    )}
                    <Button
                      size="icon"
                      variant="ghost"
                      title="Test connection"
                      disabled={testing === n.id}
                      onClick={() => test(n)}
                    >
                      <Plug className="w-4 h-4" />
                    </Button>
                    {n.tls_fingerprint && (
                      <Button
                        size="icon"
                        variant="ghost"
                        title="Stop verifying the certificate"
                        onClick={() => void forget(n)}
                      >
                        <ShieldOff className="w-4 h-4" />
                      </Button>
                    )}
                    <Button
                      size="icon"
                      variant="ghost"
                      title="Edit"
                      onClick={() => {
                        setEditing(n);
                        setDialogOpen(true);
                      }}
                    >
                      <Edit2 className="w-4 h-4" />
                    </Button>
                    <Button
                      size="icon"
                      variant="ghost"
                      title="Delete"
                      onClick={() => remove(n)}
                    >
                      <Trash2 className="w-4 h-4" />
                    </Button>
                  </div>
                </td>
              </tr>
                  ))}
                </Fragment>
              );
            })}
            {nodes.length === 0 && (
              <tr>
                <td colSpan={8} className="px-3 py-4 text-center text-muted-foreground">
                  No servers yet. Press Add server to get started.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <p className="text-sm text-muted-foreground">
        What the servers are doing now (labs, usage, stopping a lab) is on{" "}
        <Link className="underline" href="/admin/running">Running now</Link>; lab failures and what admins did are on{" "}
        <Link className="underline" href="/admin/logs">Logs</Link>.
      </p>

      <h2 className="text-xl font-semibold pt-4">Team servers</h2>
      <TeamServersPanel refresh={teamRefresh} onSetUp={setAdding} />

      <h2 className="text-xl font-semibold pt-4">Range servers</h2>
      <StaffServersPanel nodes={nodes} backup={backup} />

      <h2 id="grey-core" className="text-xl font-semibold pt-4">Grey core</h2>
      <GreyCoreBuildPanel />

      <h2 className="text-xl font-semibold pt-4">Lab templates</h2>
      <LabTemplatesPanel backupConfigured={!!backup?.configured} />

      <h2 className="text-xl font-semibold pt-4">Backup server</h2>
      <BackupServerPanel onChange={setBackup} />

      <h2 className="text-xl font-semibold pt-4">Host and network</h2>
      <HostAndNetwork nodes={nodes} />

      {adding && (
        <AddServerDialog
          server={adding === "new" ? null : adding}
          onClose={() => setAdding(null)}
          onChanged={() => {
            setTeamRefresh((n) => n + 1);
            void load();
          }}
          onPractice={() => {
            setAdding(null);
            setSetupServer(null);
            setSetupOpen(true);
          }}
          onByHand={(role) => {
            setAdding(null);
            setEditing(null);
            setStartRole(role);
            setDialogOpen(true);
          }}
          onGreyCore={() => {
            setAdding(null);
            document.getElementById("grey-core")?.scrollIntoView({ behavior: "smooth" });
          }}
        />
      )}

      <PracticeSetupDialog
        open={setupOpen}
        onOpenChange={setSetupOpen}
        onDone={load}
        backupConfigured={!!backup?.configured}
        server={setupServer}
      />

      <NodeFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editing={editing}
        startRole={startRole}
        onSaved={() => void load()}
      />
    </div>
  );
}
