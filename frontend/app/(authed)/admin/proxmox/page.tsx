"use client";

// Every Proxmox server once, on a tab for what it is for. The tab is kept in the
// address (?tab=grey), so a link or a refresh opens the same one.

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { api } from "@/lib/api";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import type { ProxmoxNode } from "@/lib/types";
import type { StaffServer, TeamServer } from "@/lib/api/teamProxmox";
import { SERVER_TABS, type NodeRole, type ServerTab } from "@/lib/proxmox/roles";

import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Plus } from "lucide-react";
import type { BackupServerInfo } from "@/lib/api/practiceServers";
import { PracticeSetupDialog } from "./_components/PracticeSetupDialog";
import { BackupServerPanel } from "./_components/BackupServerPanel";
import { LabTemplatesPanel } from "./_components/LabTemplatesPanel";
import { ServersTable, needsYou, toRows } from "./_components/ServersTable";
import { GreyCoreBuildPanel } from "./_components/GreyCoreBuildPanel";
import { AddServerDialog } from "./_components/AddServerDialog";
import { NodeFormDialog } from "./_components/NodeFormDialog";

export default function ProxmoxPage() {
  return (
    <Suspense fallback={null}>
      <ProxmoxServers />
    </Suspense>
  );
}

function ProxmoxServers() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const asked = params.get("tab");
  const tab: ServerTab = SERVER_TABS.find((t) => t.id === asked)?.id ?? "blue";
  const setTab = (next: ServerTab) => router.replace(`${pathname}?tab=${next}`, { scroll: false });

  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [nodes, setNodes] = useState<ProxmoxNode[]>([]);
  const [teams, setTeams] = useState<TeamServer[]>([]);
  const [staff, setStaff] = useState<StaffServer[]>([]);
  const rows = useMemo(() => toRows(nodes, teams, staff), [nodes, teams, staff]);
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
      const [n, t, s] = await Promise.all([api.listProxmoxNodes(), api.listTeamServers(), api.listStaffServers()]);
      setNodes(n ?? []);
      setTeams(t);
      setStaff(s);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the servers");
    } finally {
      setLoading(false);
      setLoadedOnce(true);
    }
  }, [allowed]);

  // Again when the backup server was connected: it is in the list too.
  useEffect(() => {
    void load();
  }, [load, backup?.updated_at]);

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
        Only the platform administrator can manage the Proxmox servers.
      </div>
    );
  }

  if (loading && !loadedOnce) {
    return <div className="p-6 text-sm text-muted-foreground">Loading the servers…</div>;
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Proxmox servers</h1>
          <p className="text-sm text-muted-foreground">
            Every server in the range, by what it is for.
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

      <Tabs value={tab} onValueChange={(t) => setTab(t as ServerTab)}>
        <TabsList className="flex-wrap h-auto">
          {SERVER_TABS.map((t) => {
            const inTab = rows.filter((r) => r.tab === t.id);
            const waiting = inTab.filter(needsYou).length;
            return (
              <TabsTrigger key={t.id} value={t.id} className="gap-2 data-[state=active]:bg-none data-[state=active]:bg-white/10 data-[state=active]:text-foreground">
                <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${t.dot}`} />
                {t.label}
                <span className="text-muted-foreground">{inTab.length}</span>
                {waiting > 0 && <span className="text-amber-500">{waiting} to do</span>}
              </TabsTrigger>
            );
          })}
        </TabsList>
      </Tabs>

      <p className="text-sm text-muted-foreground">{SERVER_TABS.find((t) => t.id === tab)?.about}</p>

      <ServersTable
        tab={tab}
        rows={rows.filter((r) => r.tab === tab)}
        testing={testing}
        onChanged={() => void load()}
        onSetUp={setAdding}
        onTest={(n) => void test(n)}
        onForget={(n) => void forget(n)}
        onRemove={(n) => void remove(n)}
        onEdit={(n) => {
          setEditing(n);
          setDialogOpen(true);
        }}
        onPracticeSetup={(n) => {
          setSetupServer(n);
          setSetupOpen(true);
        }}
      />

      {tab === "practice" && (
        <>
          <h2 className="text-xl font-semibold pt-4">Lab templates</h2>
          <LabTemplatesPanel backupConfigured={!!backup?.configured} />
        </>
      )}
      {tab === "grey" && (
        <>
          <h2 className="text-xl font-semibold pt-4">Build a grey</h2>
          <GreyCoreBuildPanel />
        </>
      )}
      {/* Kept loaded on every tab: the others need to know if a backup server is connected. */}
      <div className={tab === "white" ? "space-y-3" : "hidden"}>
        <h2 className="text-xl font-semibold pt-4">Backups</h2>
        <BackupServerPanel onChange={setBackup} />
      </div>

      <p className="text-sm text-muted-foreground">
        What the servers are doing now is on{" "}
        <Link className="underline" href="/admin/running">Running now</Link>. What failed and what admins did is on{" "}
        <Link className="underline" href="/admin/logs">Logs</Link>.
      </p>

      {adding && (
        <AddServerDialog
          server={adding === "new" ? null : adding}
          onClose={() => setAdding(null)}
          onChanged={() => {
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
            setTab("grey");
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
